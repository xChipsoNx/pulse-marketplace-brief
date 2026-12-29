import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import advisor
import server
from brief import BASE_DIR


class DashboardTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for ctx in (patch.object(server, "BASE_DIR", Path(tmp.name)),
                    patch.dict(server.config, {k: "test" for k in server.KEYS}),
                    patch.dict(server.reports, {}, clear=True)):
            ctx.start()
            self.addCleanup(ctx.stop)
        self.csv = (BASE_DIR / "data/sample.csv").read_bytes()
        self.report = server.process("/upload", self.csv)
        self.tasks = server.reports[self.report["id"]][1]

    def test_dashboard_totals(self):
        self.assertEqual(self.report["affected"], 4)
        self.assertEqual(self.report["signals"], 5)
        self.assertEqual(self.report["totals"][-1],
                         dict(day="06.10", revenue=116100, orders=222, ad=8360))
        self.assertEqual(self.report["text"].count("RUG-08"), 1)

    def test_excel_semicolon(self):
        self.assertEqual(server.process("/upload", self.csv.replace(b",", b";"))["text"],
                         self.report["text"])

    def test_no_signals(self):
        clean = b"\n".join(line for line in self.csv.splitlines()
                           if b"CLOCK-06" in line or b"date" in line)
        report = server.process("/upload", clean)
        self.assertEqual(report["signals"], 0)
        with self.assertRaises(ValueError):
            server.process("/ai", report)

    def test_reject_invalid_actions_and_added_facts(self):
        for raw in ('{"choices":{"p0":true}}', '{"choices":{"p0":-1}}',
                    '{"choices":{"p0":2}}', '{"choices":{"p0":"0"}}',
                    '{"choices":{"p0":0},"sales":123}', '{"choices":{"p0":1,"p0":0}}',
                    '{"choices":{"p1":0}}', '{"choices":{}}', 'not json'):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                advisor.verify(raw, self.tasks[:1])

    @patch("advisor.urlopen")
    def test_verified_ai_anonymous_request(self, connection):
        content = json.dumps({"choices": {t["id"]: 1 for t in self.tasks}})
        connection.return_value = io.BytesIO(json.dumps(
            {"choices": [{"message": {"content": content}}]}).encode())
        result = server.process("/ai", self.report)
        self.assertEqual(result["mode"], "verified")
        self.assertNotIn(b"MUG-02", connection.call_args.args[0].data)
        for task, product in zip(self.tasks, result["products"]):
            self.assertEqual(product["action"], task["actions"][1])
            self.assertEqual(product["facts"], task["facts"])

    @patch("advisor.urlopen", side_effect=TimeoutError())
    def test_timeout_keeps_local_plan(self, connection):
        result = server.process("/ai", self.report)
        self.assertEqual(result["mode"], "fallback")
        self.assertEqual(result["text"], self.report["text"])

    @patch("advisor.urlopen")
    def test_missing_products_fallback(self, connection):
        connection.return_value = io.BytesIO(b'{"choices":[{"message":{"content":"{}"}}]}')
        result = server.process("/ai", self.report)
        self.assertEqual(result["mode"], "fallback")
        self.assertEqual(result["text"], self.report["text"])

    @patch("server.send_telegram", return_value=123)
    def test_send_only_saved_preview_once(self, send):
        request = dict(id=self.report["id"], text="altered")
        self.assertEqual(server.process("/send", request)["message_id"], 123)
        with self.assertRaises(ValueError):
            server.process("/send", request)
        send.assert_called_once_with(self.report["text"], "test", "test")


class TelegramPairingTests(unittest.TestCase):
    code = "pulse-abcdef123456"

    def lookup(self, messages):
        updates = [{"message": {"chat": {"type": kind, "id": number}, "text": text}}
                   for kind, number, text in messages]
        response = io.BytesIO(json.dumps({"result": updates}).encode())
        with patch("server.urlopen", return_value=response):
            return server.process("/find-chat", {"token": "123:test", "code": self.code})

    def test_only_matching_private_chat_is_selected(self):
        result = self.lookup([("group", -7, self.code), ("private", 8, self.code + "x"),
                              ("private", 9, self.code), ("private", 9, self.code)])
        self.assertEqual(result, {"chat_id": "9"})

    def test_missing_or_ambiguous_match(self):
        for messages in ([], [("private", 8, self.code), ("private", 9, self.code)]):
            with self.subTest(messages=messages), self.assertRaises(ValueError):
                self.lookup(messages)

    @patch("server.urlopen")
    def test_malformed_input_stays_local(self, connection):
        for token, code in (("bad", self.code), ("123:test", "wrong")):
            with self.assertRaises(ValueError):
                server.find_chat(token, code)
        connection.assert_not_called()

    @patch("server.urlopen")
    def test_webhook_conflict_does_not_expose_token(self, connection):
        connection.side_effect = server.HTTPError("https://example.com/123:test", 409,
                                                 "Conflict", {}, None)
        with self.assertRaisesRegex(ValueError, "webhook") as error:
            server.find_chat("123:test", self.code)
        self.assertNotIn("123:test", str(error.exception))
