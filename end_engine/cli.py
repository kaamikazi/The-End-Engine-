"""Run one task through the Engine from the command line.

Offline:      end-engine --mock "Design a bounded memory store for an agent."
Local Ollama: end-engine --model qwen3:8b "Summarise the tradeoffs of write-ahead logging."
Hosted:       end-engine --model gpt-4o-mini --base-url https://api.openai.com/v1 --api-key-env OPENAI_API_KEY "..."

The answer goes to stdout; the gate, stop reason and trajectory path go to stderr, so the answer can be piped.
"""
import argparse
import json
import logging
import sys

from .config import EngineConfig
from .engine import EndEngine
from .models import MockProvider, OpenAICompatibleProvider


def build_parser():
    parser = argparse.ArgumentParser(prog="end-engine", description="Run one task through END Engine.")
    parser.add_argument("task", help="The task text, or - to read it from stdin")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--model", help="Model name on an OpenAI-compatible server (e.g. an Ollama tag)")
    source.add_argument("--mock", action="store_true", help="Use the deterministic offline MockProvider")
    parser.add_argument("--base-url", default="http://127.0.0.1:11434/v1",
                        help="OpenAI-compatible base URL (default: local Ollama)")
    parser.add_argument("--api-key-env", help="Name of the environment variable holding the API key")
    parser.add_argument("--timeout", type=float, default=300.0, help="Seconds per model call (default 300)")
    parser.add_argument("--temperature", type=float)
    parser.add_argument("--max-tokens", type=int)
    parser.add_argument("--seed", type=int)
    parser.add_argument("--mode", choices=("fast", "normal", "deep", "critical"),
                        help="Override the analyzer's complexity classification")
    parser.add_argument("--max-cycles", type=int, help="Cap on revision cycles")
    parser.add_argument("--native", action="store_true",
                        help="Generate the answer as free text from the task itself (candidate_generation='native')")
    parser.add_argument("--output-dir", default="trajectories", help="Where the JSONL trajectory is written")
    parser.add_argument("--json", action="store_true", help="Print the full result as JSON instead of the answer")
    parser.add_argument("--verbose", action="store_true", help="Log Engine progress to stderr")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    task = sys.stdin.read() if args.task == "-" else args.task
    if not task.strip():
        parser.error("the task is empty")
    if args.verbose:
        logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stderr)
    try:
        if args.mock:
            provider = MockProvider()
        else:
            provider = OpenAICompatibleProvider(args.model, base_url=args.base_url, api_key_env=args.api_key_env,
                                                timeout_seconds=args.timeout, temperature=args.temperature,
                                                max_tokens=args.max_tokens, seed=args.seed)
        config = EngineConfig(ledger_dir=args.output_dir, verbose=args.verbose,
                              candidate_generation="native" if args.native else "structured")
        result = EndEngine(config, provider=provider).run(task, mode=args.mode, max_cycles=args.max_cycles)
    except ValueError as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(result.as_dict(), ensure_ascii=False, indent=2, default=str))
    else:
        print(result.answer)
        print(f"[END] gate={result.quality_gate} stop={result.termination_reason.value} "
              f"trajectory={result.trajectory_path}", file=sys.stderr)
    # A run that returns no answer (blocked or failed) exits nonzero so scripts can notice.
    return 0 if result.answer else 2


if __name__ == "__main__":
    raise SystemExit(main())
