import json
import os
import subprocess
import sys
import unittest
import uuid
from unittest.mock import patch

import connections
import server


class ConnectionTests(unittest.TestCase):
    def setUp(self):
        for ctx in (patch.dict(os.environ, {k: "" for k in connections.KEYS}),
                    patch.dict(server.saved, {}, clear=True),
                    patch.dict(server.config, {k: "" for k in connections.KEYS}),
                    patch.object(server, "storage_error", False),
                    patch.object(connections, "TARGET", "PulseBrief/test-" + uuid.uuid4().hex)):
            ctx.start()
            self.addCleanup(ctx.stop)

    def test_write_failure_does_not_change_live_config(self):
        with patch("connections.write", side_effect=RuntimeError("unavailable")):
            with self.assertRaises(RuntimeError):
                server.process("/config", {"GROQ_API_KEY": "dummy"})
        self.assertFalse(server.readiness()["ai"])

    def test_environment_is_not_copied(self):
        with patch.dict(os.environ, GROQ_API_KEY="dummy"), patch("connections.write") as store:
            status = server.process("/config", {"TELEGRAM_CHAT_ID": "123"})
            store.assert_called_once_with({"TELEGRAM_CHAT_ID": "123"})
            self.assertTrue(status["ai"])
            self.assertNotIn("dummy", json.dumps(status))

    @unittest.skipUnless(connections.WINDOWS, "Requires Windows")
    def test_restore_in_new_process_and_forget(self):
        self.addCleanup(connections.write, {})
        settings = dict(zip(connections.KEYS, ("example-key", "example-token", "123")))
        server.process("/config", settings)
        server.process("/config", {"GROQ_API_KEY": "", "TELEGRAM_CHAT_ID": "456"})
        program = """
import connections, sys, server
connections.TARGET = sys.argv[1]
server.restore()
assert server.readiness()['ai'] and server.readiness()['tg']
assert list(server.config.values()) == ['example-key', 'example-token', '456']
"""
        subprocess.run([sys.executable, "-B", "-c", program, connections.TARGET],
                       cwd=server.BASE_DIR, check=True)
        status = server.process("/forget", {})
        self.assertFalse(status["ai"] or status["tg"] or status["saved"])
        self.assertEqual(connections.read(), {})
