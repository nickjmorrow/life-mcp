"""The ledger_* tools: the Ledger task tracker's own MCP server (a stdio script) proxied.

Ledger keeps issues, labels, projects and cycles in one SQLite file that its apps sync to through a hub; these tools work
on the hub's own database on this Mac, so a change is numbered at once and reaches the apps on their next sync. Settings
come from the environment, defaulting to folders under the home directory: LEDGER_MCP_SCRIPT (ledger_mcp.py from the
Ledger repo), LEDGER_BIN (its `ledger` command line) and LEDGER_DB (the database). Importing this fails if the script or
the command is missing, so server.py skips the group.
"""

import os
import sys
from pathlib import Path

from fastmcp.server import create_proxy

HOME = Path.home()
SCRIPT = Path(os.environ.get("LEDGER_MCP_SCRIPT") or HOME / "Projects" / "ledger" / "mcp" / "ledger_mcp.py")
LEDGER_BIN = Path(os.environ.get("LEDGER_BIN") or HOME / ".local" / "bin" / "ledger")
DB = os.environ.get("LEDGER_DB") or str(HOME / "ledger-hub" / "ledger.sqlite")

for needed in (SCRIPT, LEDGER_BIN):
    if not needed.exists():
        raise ImportError(f"{needed} is missing")

# The script is standard library only, so the connector's own interpreter runs it (launchd's PATH has no python).
mcp = create_proxy(
    {
        "mcpServers": {
            "ledger": {
                "command": sys.executable,
                "args": [str(SCRIPT)],
                "env": {
                    "LEDGER_DB": DB,
                    "LEDGER_BIN": str(LEDGER_BIN),
                    "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
                    "LEDGER_DEVICE": "hub",  # this copy is the sync hub itself:
                    "LEDGER_AUTOSYNC": "0",
                },
            }
        }
    },  # it numbers issues and has nothing to sync with
    # The script speaks the plain initialize-handshake protocol, like the Forge server.
    mode="legacy",
    name="Ledger",
)
