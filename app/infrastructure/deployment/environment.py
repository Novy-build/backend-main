"""Build-time environment file shared by deployment providers."""

from __future__ import annotations

import json


def runtime_environment_file(*, runtime_base_url: str, extra_headers: str) -> bytes:
    """Render the public `.env.production` file for a generated application.

    Only public values are written. The runtime origin tells the generated app
    where `/runtime/v1` lives; extra headers support hosted development
    tunnels that require a bypass header.
    """
    lines = [f"VITE_NOVY_RUNTIME_BASE_URL={runtime_base_url.rstrip('/')}"]
    if extra_headers.strip():
        lines.append(f"VITE_NOVY_RUNTIME_EXTRA_HEADERS={_canonical(extra_headers)}")
    return ("\n".join(lines) + "\n").encode("utf-8")


def _canonical(value: str) -> str:
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        return value
    if not isinstance(parsed, dict):
        return value
    return json.dumps(
        {str(name): str(item) for name, item in parsed.items()},
        sort_keys=True,
        separators=(",", ":"),
    )
