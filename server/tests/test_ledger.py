"""The ledger_* tools: Ledger's stdio MCP server proxied. Skipped where Ledger isn't installed."""

import asyncio
import importlib
import json
import os
from pathlib import Path

import pytest
from fastmcp import Client, FastMCP

import server

SCRIPT = Path(os.environ.get("LEDGER_MCP_SCRIPT") or Path.home() / "Projects" / "ledger" / "mcp" / "ledger_mcp.py")
LEDGER = Path(os.environ.get("LEDGER_BIN") or Path.home() / ".local" / "bin" / "ledger")

pytestmark = pytest.mark.skipif(not (SCRIPT.exists() and LEDGER.exists()), reason="Ledger isn't installed here")


@pytest.fixture()
def mounted(tmp_path, monkeypatch):
    monkeypatch.setenv("LEDGER_DB", str(tmp_path / "ledger.sqlite"))
    import ledger_proxy

    importlib.reload(ledger_proxy)
    target = FastMCP("t")
    assert server.mount(server.group("ledger"), target)
    return target


def run_in_one_loop(target, scenario):
    """The proxy keeps its connection to the event loop that opened it, so a scenario makes all its calls inside one."""

    async def go():
        async with Client(target) as c:

            async def call(tool, **args):
                r = await c.call_tool(tool, args)
                return json.loads(r.content[0].text)

            return await scenario(call)

    return asyncio.run(go())


def test_the_tools_keep_their_own_names(mounted):
    async def names():
        async with Client(mounted) as c:
            return {t.name for t in await c.list_tools()}

    got = asyncio.run(names())
    assert {"ledger_summary", "ledger_issues", "ledger_issue", "ledger_create_issue", "ledger_edit_issue"} <= got
    assert not any(n.startswith("ledger_ledger_") for n in got)


def test_an_issue_is_numbered_at_once_listed_and_completed(mounted):
    async def scenario(call):
        made = await call("ledger_create_issue", title="Water the fern")
        listed = [i["title"] for i in await call("ledger_issues", status=["todo", "inbox", "today"])]
        await call("ledger_edit_issue", ref=made["identifier"], status="done")
        shown = await call("ledger_issue", ref=made["identifier"])
        return made, listed, shown, await call("ledger_summary")

    made, listed, shown, summary = run_in_one_loop(mounted, scenario)
    assert made["number"] == 1 and made["identifier"].endswith("-1")  # the hub's database gives the number itself
    assert listed == ["Water the fern"]
    assert shown["status"] == "done" and summary["counts"]["done"] == 1


def test_a_missing_install_means_the_group_is_skipped(monkeypatch, tmp_path):
    monkeypatch.setenv("LEDGER_MCP_SCRIPT", str(tmp_path / "nope.py"))
    import ledger_proxy

    with pytest.raises(ImportError):
        importlib.reload(ledger_proxy)
    monkeypatch.delenv("LEDGER_MCP_SCRIPT")
    importlib.reload(ledger_proxy)
