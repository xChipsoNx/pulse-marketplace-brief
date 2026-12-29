import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from brief import BASE_DIR, analyze, load_export, render, send_telegram


class BriefTests(unittest.TestCase):
    def setUp(self):
        self.records = load_export(BASE_DIR / "data" / "sample.csv")

    def test_sample_signals_and_boundaries(self):
        day, sku_count, signals = analyze(self.records)
        self.assertEqual(sku_count, 12)
        self.assertEqual(
            [(signal.priority, signal.sku) for signal in signals],
            [(1, "MUG-02"), (2, "RUG-08"), (2, "VASE-05"), (3, "BASKET-04"), (3, "RUG-08")],
        )
        summary = render(day, sku_count, signals)
        for expected in ("4 из 12 SKU", "2.3 дн.", "27.8%", "47%", "при нулевой выручке"):
            self.assertIn(expected, summary)

    def test_missing_day_is_not_treated_as_zero(self):
        with self.assertRaisesRegex(ValueError, "LAMP-01"):
            analyze(self.records[1:])

    def test_rejects_duplicate_rows(self):
        sample = (BASE_DIR / "data" / "sample.csv").read_text(encoding="utf-8").splitlines()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "duplicate.csv"
            path.write_text("\n".join(sample + [sample[1]]) + "\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "повтор SKU"):
                load_export(path)

    @patch("brief.urlopen")
    def test_telegram_posts_summary_and_reads_confirmation(self, urlopen_mock):
        urlopen_mock.return_value = io.BytesIO(b'{"ok": true, "result": {"message_id": 42}}')
        self.assertEqual(send_telegram("Сводка", "test-token", "123"), 42)
        (request,), kwargs = urlopen_mock.call_args
        self.assertEqual(request.method, "POST")
        self.assertEqual(request.full_url, "https://api.telegram.org/bottest-token/sendMessage")
        self.assertEqual(json.loads(request.data), {"chat_id": "123", "text": "Сводка"})
        self.assertEqual(kwargs["timeout"], 15)

    @patch("brief.urlopen")
    def test_network_failure_does_not_repeat_or_print_token(self, urlopen_mock):
        urlopen_mock.side_effect = URLError("failed request mentioning test-token")
        with self.assertRaises(RuntimeError) as error:
            send_telegram("Сводка", "test-token", "123")
        self.assertNotIn("test-token", str(error.exception))
        urlopen_mock.assert_called_once()

    @patch("brief.urlopen")
    def test_http_failure_does_not_print_token(self, urlopen_mock):
        urlopen_mock.side_effect = HTTPError("https://example.com/test-token", 403, "Forbidden", {}, None)
        with self.assertRaisesRegex(RuntimeError, "HTTP 403") as error:
            send_telegram("Сводка", "test-token", "123")
        self.assertNotIn("test-token", str(error.exception))


if __name__ == "__main__":
    unittest.main()
