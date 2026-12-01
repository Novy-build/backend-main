"""Run the assistant benchmark suite and emit aggregate-only results.

The default run is fully deterministic and safe for CI. Live provider calls are
strictly opt-in via NOVY_ASSISTANT_BENCHMARK_LIVE=1 and require the explicit
OpenCode password environment variable. Raw prompts, media, and provider
responses are never written to disk.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path

from app.infrastructure.assistant.opencode import OpenCodeAssistantModel, OpenCodeModelConfig
from app.tools.assistant_benchmark import (
    LIVE_PASSWORD_ENV,
    evaluation_summary,
    live_opt_in_enabled,
    run_deterministic_evaluation,
    run_live_evaluation,
)


async def _live_model() -> OpenCodeAssistantModel:
    password = os.getenv(LIVE_PASSWORD_ENV, "")
    if not password:
        raise SystemExit(f"Live evaluation requires {LIVE_PASSWORD_ENV}.")
    model_id = os.getenv("NOVY_OPENCODE_MODEL", "gpt-6.1-terra")
    return OpenCodeAssistantModel(
        base_url=os.getenv("NOVY_OPENCODE_BASE_URL", "http://127.0.0.1:4096"),
        username=os.getenv("NOVY_OPENCODE_USERNAME", "opencode"),
        password=password,
        models=(
            OpenCodeModelConfig(
                id=model_id,
                name=model_id,
                provider_id=os.getenv("NOVY_OPENCODE_PROVIDER_ID", "opencode"),
                model_id=model_id,
                variant=os.getenv("NOVY_OPENCODE_VARIANT") or None,
                require_zero_cost=False,
                cost_warning=True,
                usage_note="Explicit opt-in live evaluation.",
            ),
        ),
        default_model_id=model_id,
        agent_id=os.getenv("NOVY_OPENCODE_AGENT_ID", "novy-assistant"),
        directory=os.getenv("NOVY_OPENCODE_DIRECTORY", "."),
        timeout_seconds=60,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live", action="store_true", help="Call the explicitly selected provider."
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Optional path for the aggregate JSON report (content-free).",
    )
    args = parser.parse_args()

    if args.live and not live_opt_in_enabled():
        raise SystemExit(
            "Live evaluation is disabled. Set NOVY_ASSISTANT_BENCHMARK_LIVE=1 to opt in."
        )

    if args.live:
        model = asyncio.run(_live_model())
        outcomes = asyncio.run(run_live_evaluation(model))
    else:
        outcomes = run_deterministic_evaluation()

    summary = evaluation_summary(outcomes)
    payload = json.dumps(summary, indent=2, ensure_ascii=False)
    if args.output:
        output = args.output.expanduser().resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(payload + "\n", encoding="utf-8")
    print(payload)
    return 0 if summary["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
