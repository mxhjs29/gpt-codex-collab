"""Exercise the real stdio transport with a temporary home and a stand-in CLI."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

FAKE_CODEX = r'''#!/usr/bin/env python3
import json
import sys
from pathlib import Path

if sys.argv[1] == "app-server":
    replies = {
        "initialize": {},
        "config/read": {"config": {}},
        "model/list": {"data": [{"model": "test-model", "isDefault": True,
            "defaultReasoningEffort": "low", "supportedReasoningEfforts": [{"reasoningEffort": "low"}]}]},
    }
    for line in sys.stdin:
        req = json.loads(line)
        if "id" in req:
            print(json.dumps({"id": req["id"], "result": replies[req["method"]]}), flush=True)
else:
    assert sys.argv[1] == "exec" and sys.argv[-1] == "-"
    follow = "resume" in sys.argv
    if follow:
        assert sys.argv[-2] == "fixture-thread"
    request = sys.stdin.read().splitlines()[-1]
    Path("result.txt").write_text(request)
    print(json.dumps({"type": "thread.started", "thread_id": "fixture-thread"}))
    print(json.dumps({"type": "item.completed", "item": {"type": "agent_message", "text": request}}))
    print(json.dumps({"type": "turn.completed"}))
'''

LOCAL = """
import bridge, sys
from pathlib import Path
bridge.SSH = (sys.executable, "-I", str(Path("worker.py").resolve()))
bridge.server.run(transport="stdio")
"""


class ClientTest(unittest.IsolatedAsyncioTestCase):
    async def test_round_trip(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            (home / "collab-projects/example").mkdir(parents=True)
            cli = home / ".local/bin/codex"
            cli.parent.mkdir(parents=True)
            cli.write_text(FAKE_CODEX)
            cli.chmod(0o700)
            server = StdioServerParameters(command=sys.executable, args=["-B", "-c", LOCAL],
                                           env={"HOME": folder, "PATH": "/usr/bin:/bin"},
                                           cwd=Path(__file__).resolve().parent)
            async with stdio_client(server) as (read, write), ClientSession(read, write) as client:
                await client.initialize()
                tools = {t.name: t for t in (await client.list_tools()).tools}
                self.assertEqual(set(tools), {"server_list", "server_read", "codex_options",
                                              "codex_status", "codex_start", "codex_continue"})
                self.assertEqual({n for n, t in tools.items() if not t.annotations.readOnlyHint},
                                 {"codex_start", "codex_continue"})
                self.assertEqual((await client.list_resources()).resources, [])
                self.assertEqual((await client.list_prompts()).prompts, [])

                async def call(tool, **params):
                    result = await client.call_tool(tool, params)
                    self.assertFalse(result.isError, result.content)
                    return result.structuredContent or json.loads(result.content[0].text)

                self.assertEqual((await call("server_list"))["entries"], ["example/"])
                self.assertTrue((await client.call_tool("server_read", {"path": "../outside"})).isError)
                self.assertTrue((await client.call_tool("codex_start", {"task_id": "x"})).isError)
                self.assertEqual((await call("codex_options"))["model"], "test-model")
                task = "fixture-01"
                start = await call("codex_start", task_id=task, directory="example", prompt="first")
                self.assertEqual(start["directory"], "example")
                for turn, prompt in enumerate(["first", "second"], 1):
                    if turn == 2:
                        await call("codex_continue", task_id=task, after_turn=1, prompt=prompt, gpu=-1)
                    status = await call("codex_status", task_id=task, wait_seconds=8)
                    self.assertEqual((status["turn"], status["state"], status["result"]),
                                     (turn, "completed", prompt), status)
                    self.assertEqual((await call("server_read", path="example/result.txt"))["file_text"], prompt)
