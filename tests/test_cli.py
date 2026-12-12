"""The end-engine command line, offline (MockProvider and a fake OpenAI-compatible transport)."""
import contextlib
import io
import json
import tempfile
import unittest
from unittest import mock

from end_engine import cli
from tests.test_openai_compat import FakeTransport


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = cli.main(argv)
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue()


class CliTests(unittest.TestCase):
    def test_mock_run_prints_answer_and_summary(self):
        with tempfile.TemporaryDirectory() as directory:
            code, out, err = run(["--mock", "--mode", "fast", "--output-dir", directory, "uppercase hello"])
        self.assertEqual((code, out), (0, "HELLO\n"))
        self.assertIn("gate=", err)
        self.assertIn("trajectory=", err)

    def test_json_output(self):
        with tempfile.TemporaryDirectory() as directory:
            code, out, _ = run(["--mock", "--json", "--mode", "fast", "--output-dir", directory, "uppercase hi"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["answer"], "HI")

    def test_model_flag_builds_openai_compatible_provider(self):
        transport = FakeTransport("OK")
        real = cli.OpenAICompatibleProvider
        with tempfile.TemporaryDirectory() as directory, mock.patch.object(
                cli, "OpenAICompatibleProvider", lambda *a, **k: real(*a, transport=transport, **k)):
            code, out, _ = run(["--model", "qwen3:8b", "--native", "--mode", "fast", "--temperature", "0",
                                "--output-dir", directory, "Say OK"])
        self.assertEqual((code, out), (0, "OK\n"))
        self.assertEqual(transport.calls[0]["body"]["model"], "qwen3:8b")
        self.assertEqual(transport.calls[0]["body"]["temperature"], 0.0)

    def test_reads_task_from_stdin(self):
        with tempfile.TemporaryDirectory() as directory, mock.patch("sys.stdin", io.StringIO("uppercase abc\n")):
            code, out, _ = run(["--mock", "--mode", "fast", "--output-dir", directory, "-"])
        self.assertEqual((code, out.strip()), (0, "ABC"))

    def test_rejects_bad_arguments(self):
        for argv in (["uppercase hi"], ["--mock", "--model", "m", "x"], ["--mock", "   "],
                     ["--model", "m", "--timeout", "0", "x"], ["--mock", "--max-cycles", "-1", "x"]):
            with self.subTest(argv=argv):
                code, _, err = run(argv)
                self.assertEqual(code, 2)
                self.assertIn("usage:", err)


if __name__ == "__main__":
    unittest.main()
