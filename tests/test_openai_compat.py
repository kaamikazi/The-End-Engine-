"""Offline tests for the OpenAI-compatible adapter. No network: a fake transport or a loopback test server."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
import tempfile
import threading
import unittest
from unittest import mock

import end_engine
from end_engine import EndEngine, EngineConfig, OpenAICompatibleProvider, OpenAICompatibleSettings
from end_engine.models import ModelRequest
from end_engine.models.openai_compat import OpenAICompatibleError, render
from end_engine.models.schema import CANDIDATE


def reply(content, finish="stop", usage=None):
    data = {"choices": [{"index": 0, "message": {"role": "assistant", "content": content}, "finish_reason": finish}]}
    if usage is not None:
        data["usage"] = usage
    return data


class FakeTransport:
    """Answers like a chat server, choosing the reply from the JSON Schema the adapter put in the prompt."""

    def __init__(self, answer="HELLO WORLD"):
        self.answer, self.calls = answer, []

    def __call__(self, url, body, headers, timeout):
        self.calls.append({"url": url, "body": body, "headers": headers, "timeout": timeout})
        text = body["messages"][-1]["content"]
        if "JSON Schema:\n" not in text:
            return reply(self.answer, usage={"prompt_tokens": 7, "completion_tokens": 3})
        properties = json.loads(text.rsplit("JSON Schema:\n", 1)[1]).get("properties", {})
        if "content" in properties:
            out = {"content": self.answer, "known_strengths": ["Exact"], "confidence": None}
        elif "passed" in properties:
            dimensions = list(properties["dimensions"]["properties"])
            out = {"passed": True, "score": 0.95, "dimensions": {d: 0.95 for d in dimensions},
                   "remaining_issues": [], "weakness_updates": []}
        else:
            raise AssertionError(f"Unexpected structured request: {sorted(properties)}")
        return reply(json.dumps(out), usage={"prompt_tokens": 11, "completion_tokens": 5})


class SettingsTests(unittest.TestCase):
    def test_rejects_invalid_settings(self):
        for options in ({"base_url": "ftp://example.com"}, {"base_url": "not a url"},
                        {"base_url": "http://localhost:notaport/v1"}, {"timeout_seconds": 0},
                        {"timeout_seconds": float("inf")}, {"timeout_seconds": True}, {"max_tokens": 0},
                        {"temperature": -1}, {"seed": 1.5}, {"api_key_env": ""},
                        {"extra_body": {"model": "other"}}, {"extra_body": {"x": float("nan")}}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                OpenAICompatibleSettings("m", **options)
        with self.assertRaises(ValueError):
            OpenAICompatibleSettings("  ")

    def test_settings_object_or_options_not_both(self):
        settings = OpenAICompatibleSettings("m")
        self.assertIs(OpenAICompatibleProvider(settings=settings).settings, settings)
        with self.assertRaises(ValueError):
            OpenAICompatibleProvider("m", settings=settings)

    def test_metadata_is_json_safe_and_hides_credentials(self):
        provider = OpenAICompatibleProvider("m", base_url="https://user:secret@api.example.com/v1/?token=abc#x",
                                            api_key_env="EXAMPLE_KEY")
        metadata = provider.metadata()
        json.dumps(metadata, allow_nan=False)
        self.assertEqual(metadata["base_url"], "https://api.example.com/v1")
        self.assertNotIn("secret", json.dumps(metadata))
        self.assertTrue(metadata["authenticated"])


class RequestTests(unittest.TestCase):
    def test_structured_request_carries_context_schema_and_json_mode(self):
        transport = FakeTransport()
        provider = OpenAICompatibleProvider("m", transport=transport, temperature=0.2, max_tokens=512, seed=7,
                                            system="Be exact.", extra_body={"top_p": 0.8}, timeout_seconds=30)
        request = ModelRequest("initial_candidate", "Answer the task.", {"task": "uppercase hi"}, CANDIDATE)
        response = provider.generate_structured(request)
        call = transport.calls[0]
        body = call["body"]
        self.assertEqual(call["url"], "http://127.0.0.1:11434/v1/chat/completions")
        self.assertEqual(call["timeout"], 30.0)
        self.assertEqual(body["messages"][0], {"role": "system", "content": "Be exact."})
        self.assertEqual(body["messages"][1]["content"], render(request))
        self.assertIn('"task": "uppercase hi"', body["messages"][1]["content"])
        self.assertEqual(body["response_format"], {"type": "json_object"})
        self.assertEqual((body["temperature"], body["max_tokens"], body["seed"], body["top_p"]), (0.2, 512, 7, 0.8))
        self.assertFalse(body["stream"])
        self.assertIsInstance(response.content, str)  # The Engine parses and validates it.
        self.assertEqual(response.usage, {"input_tokens": 11, "output_tokens": 5})
        self.assertEqual(response.finish_reason, "stop")

    def test_text_request_has_no_json_mode_and_reports_cut_off(self):
        calls = []
        provider = OpenAICompatibleProvider("m", transport=lambda *a: calls.append(a) or reply("partial", "length"),
                                            json_mode=True)
        response = provider.generate(ModelRequest("initial_candidate", "Say hi", {}, None))
        self.assertNotIn("response_format", calls[0][1])
        self.assertEqual(calls[0][1]["messages"], [{"role": "user", "content": "Say hi"}])
        self.assertEqual((response.content, response.finish_reason, response.usage), ("partial", "length", None))

    def test_json_mode_can_be_disabled(self):
        transport = FakeTransport()
        OpenAICompatibleProvider("m", transport=transport, json_mode=False).generate_structured(
            ModelRequest("initial_candidate", "Answer.", {}, CANDIDATE))
        self.assertNotIn("response_format", transport.calls[0]["body"])

    def test_api_key_is_read_from_environment_at_call_time(self):
        transport = FakeTransport()
        provider = OpenAICompatibleProvider("m", transport=transport, api_key_env="END_TEST_KEY")
        request = ModelRequest("x", "hi", {}, None)
        with mock.patch.dict(os.environ, {"END_TEST_KEY": ""}):
            with self.assertRaises(OpenAICompatibleError) as caught:
                provider.generate(request)
        self.assertEqual(caught.exception.category, "missing_api_key")
        self.assertEqual(transport.calls, [])
        with mock.patch.dict(os.environ, {"END_TEST_KEY": "sk-test"}):
            provider.generate(request)
        self.assertEqual(transport.calls[0]["headers"]["Authorization"], "Bearer sk-test")
        self.assertNotIn("sk-test", json.dumps(provider.metadata()))

    def test_malformed_responses_raise_categorised_errors(self):
        request = ModelRequest("x", "hi", {}, None)
        for data, category in ((["not", "a", "dict"], "protocol_failure"), ({"error": {"message": "boom"}}, "server_error"),
                               ({"choices": []}, "protocol_failure"),
                               ({"choices": [{"message": {"content": None}}]}, "empty_response")):
            with self.subTest(data=data), self.assertRaises(OpenAICompatibleError) as caught:
                OpenAICompatibleProvider("m", transport=lambda *a, d=data: d).generate(request)
            self.assertEqual(caught.exception.category, category)

    def test_ignores_invalid_usage_counts(self):
        provider = OpenAICompatibleProvider("m", transport=lambda *a: reply("ok", usage={"prompt_tokens": -1,
                                                                                         "completion_tokens": "5"}))
        self.assertIsNone(provider.generate(ModelRequest("x", "hi", {}, None)).usage)


class EngineIntegrationTests(unittest.TestCase):
    def test_engine_runs_with_adapter_in_both_generation_modes(self):
        for generation in ("structured", "native"):
            with self.subTest(generation=generation), tempfile.TemporaryDirectory() as directory:
                transport = FakeTransport()
                engine = EndEngine(EngineConfig(ledger_dir=directory, candidate_generation=generation),
                                   provider=OpenAICompatibleProvider("test-model", transport=transport))
                result = engine.run("uppercase hello world", mode="fast")
                record = engine.last_trajectory
                self.assertEqual(result.answer, "HELLO WORLD")
                self.assertEqual(record["model"]["provider"], "openai-compatible")
                self.assertEqual(len(record["model_calls"]), len(transport.calls))
                self.assertTrue(all(call["error"] is None for call in record["model_calls"]))

    def test_invalid_json_is_left_to_engine_protocol_handling(self):
        with tempfile.TemporaryDirectory() as directory:
            engine = EndEngine(EngineConfig(ledger_dir=directory),
                               provider=OpenAICompatibleProvider("m", transport=lambda *a: reply("not json")))
            result = engine.run("uppercase hello", mode="fast")
            record = engine.last_trajectory
        self.assertEqual(result.answer, "")
        self.assertTrue(any("unparseable JSON" in (call["error"] or {}).get("message", "")
                            for call in record["model_calls"]))


class LoopbackServerTests(unittest.TestCase):
    """Exercises the real urllib transport against a server on 127.0.0.1."""

    @classmethod
    def setUpClass(cls):
        received = cls.received = []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                received.append({"path": self.path, "body": body, "auth": self.headers.get("Authorization")})
                if body["model"] == "missing":
                    self.send_response(404)
                    self.end_headers()
                    self.wfile.write(b'{"error": "model not found, echo: secret-body"}')
                    return
                payload = json.dumps(reply("pong", usage={"prompt_tokens": 2, "completion_tokens": 1})).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                pass

        cls.server = HTTPServer(("127.0.0.1", 0), Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base_url = f"http://127.0.0.1:{cls.server.server_address[1]}/v1"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        self._proxy = mock.patch.dict(os.environ, {"NO_PROXY": "127.0.0.1", "no_proxy": "127.0.0.1"})
        self._proxy.start()
        self.addCleanup(self._proxy.stop)

    def test_round_trip(self):
        provider = OpenAICompatibleProvider("m", base_url=self.base_url, timeout_seconds=10)
        response = provider.generate(ModelRequest("x", "ping", {}, None))
        self.assertEqual((response.content, response.usage), ("pong", {"input_tokens": 2, "output_tokens": 1}))
        self.assertEqual(self.received[-1]["path"], "/v1/chat/completions")
        self.assertIsNone(self.received[-1]["auth"])

    def test_http_error_keeps_status_but_not_body(self):
        provider = OpenAICompatibleProvider("missing", base_url=self.base_url, timeout_seconds=10)
        with self.assertRaises(OpenAICompatibleError) as caught:
            provider.generate(ModelRequest("x", "ping", {}, None))
        self.assertEqual((caught.exception.category, caught.exception.status), ("http_error", 404))
        self.assertNotIn("secret-body", str(caught.exception))

    def test_connection_failure_is_categorised(self):
        server = HTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler)
        port = server.server_address[1]
        server.server_close()  # Nothing listens on this port now.
        provider = OpenAICompatibleProvider("m", base_url=f"http://127.0.0.1:{port}/v1", timeout_seconds=5)
        with self.assertRaises(OpenAICompatibleError) as caught:
            provider.generate(ModelRequest("x", "ping", {}, None))
        self.assertEqual(caught.exception.category, "connection_failure")


class PackageTests(unittest.TestCase):
    def test_version_matches_pyproject(self):
        import pathlib
        import re
        text = (pathlib.Path(__file__).resolve().parents[1] / "pyproject.toml").read_text(encoding="utf-8")
        self.assertEqual(re.search(r'^version = "([^"]+)"', text, re.M).group(1), end_engine.__version__)


if __name__ == "__main__":
    unittest.main()
