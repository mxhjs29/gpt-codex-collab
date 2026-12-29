"""Local checks only. No SSH, network or Codex runs."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import worker as bridge

CATALOG = {"model": "main", "reasoning_effort": "high", "models": {
    "main": {"efforts": ["low", "medium", "high"], "default": "medium"},
    "small": {"efforts": ["low", "medium"], "default": "low"},
}}


class BridgeTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name) / "home"
        self.project = self.home / "demo"
        self.project.mkdir(parents=True)
        sandbox = patch.multiple(bridge, ROOT=self.home, STATE=Path(tmp.name))
        sandbox.start()
        self.addCleanup(sandbox.stop)

    def test_read(self):
        (self.home.parent / "outside").write_text("private")
        (self.home / "link").symlink_to(self.home.parent)
        (self.home / "hardlink").hardlink_to(self.home.parent / "outside")
        (self.home / ".env").touch()
        (self.project / "credentials.json").touch()
        os.mkfifo(self.home / "pipe")
        for path in ("../outside", "link/outside", "hardlink", ".env", "demo/credentials.json", "pipe"):
            with self.subTest(path=path), self.assertRaises((ValueError, OSError)):
                bridge.browse(dict(op="read", path=path))
        text = "训练曲线\n" * 2400
        (self.project / "log.txt").write_text(text)
        first = bridge.browse(dict(op="read", path="demo/log.txt"))
        tail = bridge.browse(dict(op="read", path="demo/log.txt", offset=first["next_offset"]))
        self.assertEqual(first["file_text"] + tail["file_text"], text)

    def test_settings(self):
        self.assertEqual(bridge.settings({}, None, CATALOG), ("main", "high"))
        prev = {"model": "main", "reasoning_effort": "medium"}
        self.assertEqual(bridge.settings({}, prev, CATALOG), ("main", "medium"))
        self.assertEqual(bridge.settings({"model": "small"}, prev, CATALOG), ("small", "low"))
        for req in [{"model": "invalid"}, {"model": "small", "reasoning_effort": "high"}]:
            with self.assertRaises(ValueError):
                bridge.settings(req, None, CATALOG)

    @patch("worker.options", return_value=CATALOG)
    @patch("worker.subprocess.Popen")
    def test_replay(self, spawn, options):
        db = bridge.connect()
        self.addCleanup(db.close)
        def catalog():
            self.assertFalse(db.in_transaction, "model discovery must not block progress updates")
            return CATALOG
        options.side_effect = catalog
        spawn.return_value.pid = os.getpid()
        req = dict(op="start", task_id="sample-01", directory="demo", prompt="test")
        first = bridge.submit(db, req)
        self.assertEqual((first["model"], first["reasoning_effort"], first["device_policy"]),
                         ("main", "high", "auto"))
        with patch.object(bridge, "gpu_ready", return_value=True):
            self.assertIn("mcp_servers.web_cuda", " ".join(bridge.command(bridge.latest(db, "sample-01"))))
        with patch.object(bridge, "gpu_ready", return_value=False):
            self.assertNotIn("mcp_servers.web_cuda", " ".join(bridge.command(bridge.latest(db, "sample-01"))))
        self.assertEqual(bridge.submit(db, req)["turn"], 1)
        with self.assertRaises(ValueError):
            bridge.submit(db, dict(req, prompt="conflict"))
        with self.assertRaises(ValueError):
            bridge.submit(db, dict(req, model="small"))
        options.assert_called_once()
        db.execute("UPDATE turns SET state='completed',thread='mock-thread'")
        db.commit()
        follow = dict(op="continue", task_id="sample-01", after_turn=1, prompt="next",
                      model="small", reasoning_effort="medium", gpu=-1)
        bridge.submit(db, follow)
        self.assertEqual(bridge.submit(db, follow)["turn"], 2)
        self.assertEqual(bridge.latest(db, "sample-01")["thread"], "mock-thread")
        cmd = bridge.command(bridge.latest(db, "sample-01"))
        self.assertEqual(cmd[cmd.index("--model") + 1], "small")
        self.assertIn('model_reasoning_effort="medium"', cmd)
        self.assertNotIn("mcp_servers.web_cuda", " ".join(cmd))
        self.assertEqual(spawn.call_count, 2)
        db.execute("UPDATE turns SET state='completed' WHERE turn=2")
        db.commit()
        next_turn = bridge.submit(db, dict(op="continue", task_id="sample-01",
                                           after_turn=2, prompt="inherit"))
        self.assertEqual((next_turn["model"], next_turn["reasoning_effort"],
                          next_turn["device_policy"]), ("small", "medium", "auto"))

    @patch("worker.options", return_value=CATALOG)
    @patch("worker.gpu_ready", return_value=False)
    @patch("worker.subprocess.Popen")
    def test_scope_and_device(self, spawn, _ready, _options):
        db = bridge.connect()
        self.addCleanup(db.close)
        spawn.return_value.pid = os.getpid()
        req = dict(op="start", task_id="scope-01", directory="demo", prompt="test")
        for update in (dict(directory="."), dict(directory=".."), dict(gpu=0)):
            with self.assertRaises(ValueError):
                bridge.submit(db, dict(req, **update))
        spawn.assert_not_called()
        bridge.submit(db, req)
        (self.project / "subdir").mkdir()
        for path in ("demo", "demo/subdir"):
            with self.assertRaises(ValueError):
                bridge.submit(db, dict(req, task_id="scope-02", directory=path))
        self.assertEqual(spawn.call_count, 1)

    def test_redaction(self):
        text = f"password=example-value\n{Path.home()}/example"
        self.assertEqual(bridge.clean(text), "password=[redacted]\n~/example")
