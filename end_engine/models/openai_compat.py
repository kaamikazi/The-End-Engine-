"""A stdlib-only adapter for any server that speaks the OpenAI Chat Completions API.

That covers a local Ollama server (``http://127.0.0.1:11434/v1``), LM Studio, llama.cpp's server, vLLM, and hosted
OpenAI-compatible endpoints. No SDK is imported and nothing is retried here: transport failures are raised so the
Engine records them as external failures, and malformed structured output is returned as text so the Engine's own
protocol repair can record and handle it.

Credentials are read from an environment variable at call time. They are never stored on the instance, never placed in
``metadata()``, and never copied into exception messages (which the Engine writes to the ledger).
"""
from dataclasses import dataclass, field
import json
import math
import os
import urllib.error
import urllib.parse
import urllib.request

from .base import ModelProvider, ModelResponse


class OpenAICompatibleError(RuntimeError):
    """Transport or protocol failure. ``category`` is a short machine-readable label; ``status`` the HTTP code."""

    def __init__(self, category, detail="", status=None):
        super().__init__(f"{category}: {detail}"[:300] if detail else category)
        self.category = category
        self.status = status


def render(request):
    """The text the model sees for an Engine request: instruction, labelled JSON context, then the output schema.

    The Engine requires adapters to send ``request.context``; it carries the task, candidate and weaknesses."""
    parts = [request.prompt]
    if request.context:
        parts.append("INPUT (JSON):\n" + json.dumps(request.context, ensure_ascii=False, sort_keys=True))
    if request.schema is not None:
        parts.append("Respond with only one JSON object that satisfies this JSON Schema:\n"
                     + json.dumps(request.schema, sort_keys=True))
    return "\n\n".join(parts)


def _public_url(url):
    """The base URL without user info, query or fragment, safe to keep in metadata and the ledger."""
    parts = urllib.parse.urlsplit(url)
    host = parts.hostname or ""
    if ":" in host:
        host = f"[{host}]"
    netloc = host + (f":{parts.port}" if parts.port else "")
    return urllib.parse.urlunsplit((parts.scheme, netloc, parts.path.rstrip("/"), "", ""))


@dataclass(frozen=True)
class OpenAICompatibleSettings:
    model: str
    base_url: str = "http://127.0.0.1:11434/v1"
    # Name of the environment variable holding the API key, or None for servers that need no key (local Ollama).
    api_key_env: str | None = None
    # The synchronous Engine cannot cancel a blocked call, so a finite timeout is required.
    timeout_seconds: float = 300.0
    temperature: float | None = None
    max_tokens: int | None = None
    seed: int | None = None
    system: str | None = None
    # Ask the server for a JSON object on structured calls ({"type": "json_object"}). Turn off for servers that reject it.
    json_mode: bool = True
    # Extra JSON fields merged into every request body, e.g. {"top_p": 0.8}. They may not override model or messages.
    extra_body: dict = field(default_factory=dict)

    def __post_init__(self):
        if not isinstance(self.model, str) or not self.model.strip():
            raise ValueError("model must be a nonempty string")
        parts = urllib.parse.urlsplit(self.base_url) if isinstance(self.base_url, str) else None
        if parts is None or parts.scheme not in ("http", "https") or not parts.hostname:
            raise ValueError("base_url must be an http(s) URL")
        try:
            parts.port
        except ValueError:
            raise ValueError("base_url has an invalid port") from None
        if self.api_key_env is not None and (not isinstance(self.api_key_env, str) or not self.api_key_env.strip()):
            raise ValueError("api_key_env must be an environment variable name or None")
        timeout = self.timeout_seconds
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("timeout_seconds must be a finite positive number")
        if self.max_tokens is not None and (type(self.max_tokens) is not int or self.max_tokens < 1):
            raise ValueError("max_tokens must be a positive integer or None")
        if self.seed is not None and type(self.seed) is not int:
            raise ValueError("seed must be an integer or None")
        if self.temperature is not None and (isinstance(self.temperature, bool) or not isinstance(self.temperature, (int, float))
                                             or not math.isfinite(self.temperature) or self.temperature < 0):
            raise ValueError("temperature must be a finite nonnegative number or None")
        if not isinstance(self.extra_body, dict) or {"model", "messages"} & self.extra_body.keys():
            raise ValueError("extra_body must be a dict that does not set model or messages")
        json.dumps(self.extra_body, allow_nan=False)


class OpenAICompatibleProvider(ModelProvider):
    """``EndEngine(provider=OpenAICompatibleProvider("qwen3:8b"))`` runs the Engine against a local Ollama model.

    ``transport`` is for tests: a callable ``(url, body: dict, headers: dict, timeout: float) -> dict``."""

    def __init__(self, model=None, *, settings=None, transport=None, **options):
        if settings is None:
            settings = OpenAICompatibleSettings(model, **options)
        elif model is not None or options:
            raise ValueError("Pass either settings or model/options, not both")
        if not isinstance(settings, OpenAICompatibleSettings):
            raise ValueError("settings must be OpenAICompatibleSettings")
        self.settings = settings
        self._transport = transport or _http_transport

    def metadata(self):
        s = self.settings
        return {"provider": "openai-compatible", "model": s.model, "base_url": _public_url(s.base_url),
                "temperature": s.temperature, "max_tokens": s.max_tokens, "seed": s.seed,
                "json_mode": s.json_mode, "authenticated": s.api_key_env is not None}

    def generate(self, request):
        return self._call(request, structured=False)

    def generate_structured(self, request):
        return self._call(request, structured=True)

    def _headers(self):
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self.settings.api_key_env is not None:
            key = os.environ.get(self.settings.api_key_env, "").strip()
            if not key:
                raise OpenAICompatibleError("missing_api_key", f"environment variable {self.settings.api_key_env} is empty")
            headers["Authorization"] = f"Bearer {key}"
        return headers

    def _body(self, request, *, structured):
        s = self.settings
        messages = ([{"role": "system", "content": s.system}] if s.system is not None else [])
        messages.append({"role": "user", "content": render(request)})
        body = {**s.extra_body, "model": s.model, "messages": messages, "stream": False}
        for name in ("temperature", "max_tokens", "seed"):
            if getattr(s, name) is not None:
                body[name] = getattr(s, name)
        if structured and s.json_mode:
            body["response_format"] = {"type": "json_object"}
        return body

    def _call(self, request, *, structured):
        url = self.settings.base_url.rstrip("/") + "/chat/completions"
        data = self._transport(url, self._body(request, structured=structured), self._headers(),
                               float(self.settings.timeout_seconds))
        if not isinstance(data, dict):
            raise OpenAICompatibleError("protocol_failure", "response is not a JSON object")
        if data.get("error"):
            raise OpenAICompatibleError("server_error", "the server returned an error object")
        choices = data.get("choices")
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            raise OpenAICompatibleError("protocol_failure", "response has no choices")
        choice = choices[0]
        message = choice.get("message") if isinstance(choice.get("message"), dict) else {}
        content = message.get("content")
        if not isinstance(content, str):
            raise OpenAICompatibleError("empty_response", "the first choice has no text content")
        finish = choice.get("finish_reason")
        usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
        counts = {target: usage[source] for source, target in (("prompt_tokens", "input_tokens"),
                                                                ("completion_tokens", "output_tokens"))
                  if type(usage.get(source)) is int and usage[source] >= 0}
        # Structured content stays a string: the Engine parses it, and records and repairs invalid JSON itself.
        return ModelResponse(content, counts or None, finish_reason=finish if isinstance(finish, str) else None)


def _http_transport(url, body, headers, timeout):
    request = urllib.request.Request(url, data=json.dumps(body, allow_nan=False).encode("utf-8"), headers=headers,
                                     method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        # The body and headers are not kept: they can echo the request or carry account details.
        raise OpenAICompatibleError("http_error", f"HTTP {exc.code}", status=exc.code) from None
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, TimeoutError):
            raise OpenAICompatibleError("timeout", f"no response within {timeout} seconds") from None
        raise OpenAICompatibleError("connection_failure", type(exc.reason).__name__) from None
    except TimeoutError:
        raise OpenAICompatibleError("timeout", f"no response within {timeout} seconds") from None
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise OpenAICompatibleError("protocol_failure", "response body is not JSON") from None
