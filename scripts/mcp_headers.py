"""Print the auth header for this project's running ok-script MCP server, for `.mcp.json`'s `headersHelper`.

ok-script writes `logs/mcp/connections/<pid>-<port>.json` with a fresh bearer token each time `main_debug.py` starts.
This picks the newest record whose process is still alive and prints `{"Authorization": "Bearer <token>"}`.
It reads the files directly instead of importing `ok`, which logs to stdout. Run `python scripts/mcp_headers.py`.
"""

import json
import sys
from pathlib import Path

import psutil

CONNECTIONS = Path(__file__).resolve().parent.parent / "logs" / "mcp" / "connections"


def newest_token() -> str | None:
    """Find the token of the newest live server record under `CONNECTIONS`.

    Returns:
        The bearer token, or None when no live server is recorded.
    """
    for path in sorted(CONNECTIONS.glob("*.json"), key=lambda path: path.stat().st_mtime, reverse=True):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if record.get("token") and psutil.pid_exists(int(record.get("pid", 0))):
            return record["token"]
    return None


if __name__ == "__main__":
    token = newest_token()
    print(json.dumps({"Authorization": f"Bearer {token}"} if token else {}))
    sys.exit(0)
