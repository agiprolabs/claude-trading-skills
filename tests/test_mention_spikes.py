import contextlib
import importlib.util
import io
import json
import os
import sys
import unittest
import urllib.error
from datetime import date, timedelta
from pathlib import Path
from unittest import mock


SCRIPT_PATH = (
    Path(__file__).resolve().parents[1]
    / "skills"
    / "mention-spikes"
    / "scripts"
    / "mention_spikes.py"
)

TODAY = date(2026, 3, 31)


def load_module():
    spec = importlib.util.spec_from_file_location("mention_spikes", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


spikes = load_module()


def make_series(values, today=TODAY):
    """One point per day, the last one dated the day before yesterday.

    This is the shape of a late 7-day response: nothing for today or yesterday.
    """
    start = today - timedelta(days=len(values) + 1)
    return [
        {"date": (start + timedelta(days=i)).isoformat(), "value": v}
        for i, v in enumerate(values)
    ]


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


def ok(data):
    return FakeResponse(json.dumps({"success": True, "data": data, "meta": None}).encode())


def http_error(status, body):
    return urllib.error.HTTPError(
        "https://example.invalid", status, "error", {}, io.BytesIO(json.dumps(body).encode())
    )


class FakeOpener:
    """Answers by (endpoint, identifier, kind) and records every request."""

    def __init__(self, routes):
        self.routes = routes
        self.requests = []

    def open(self, request, timeout=None):
        self.requests.append(request)
        url = spikes.urllib.parse.urlsplit(request.full_url)
        query = dict(spikes.urllib.parse.parse_qsl(url.query))
        key = (url.path.rsplit("/", 1)[-1], query.get("identifier"), query.get("kind"))
        answer = self.routes[key]
        if isinstance(answer, Exception):
            raise answer
        return ok(answer)


class AnalyzeTests(unittest.TestCase):
    def test_latest_day_is_compared_with_median_of_the_six_before_it(self):
        series = make_series([10, 12, 8, 10, 50, 10, 30])

        result = spikes.analyze(series, today=TODAY)

        self.assertEqual(result.day, TODAY - timedelta(days=2))
        self.assertEqual(result.latest, 30)
        self.assertEqual(result.normal_day, 10)
        self.assertAlmostEqual(result.ratio, 3.0)
        self.assertEqual(result.earlier_days, 6)

    def test_today_is_ignored_because_the_day_is_not_over(self):
        series = make_series([10] * 7)
        series.append({"date": TODAY.isoformat(), "value": 9999})

        self.assertEqual(spikes.analyze(series, today=TODAY).latest, 10)

    def test_empty_last_day_falls_back_to_the_latest_day_with_data(self):
        series = make_series([10, 10, 10, 10, 10, 40, None])

        result = spikes.analyze(series, today=TODAY)

        self.assertEqual(result.latest, 40)
        self.assertEqual(result.day, TODAY - timedelta(days=3))

    def test_missing_days_are_skipped_not_counted_as_zero(self):
        series = make_series([None, None, 10, 10, 10, 10, 20])

        result = spikes.analyze(series, today=TODAY)

        self.assertEqual(result.earlier_days, 4)
        self.assertEqual(result.normal_day, 10)

    def test_fewer_than_three_earlier_days_gives_no_answer(self):
        self.assertIsNone(spikes.analyze(make_series([10, 10, 30]), today=TODAY))
        self.assertIsNone(spikes.analyze([], today=TODAY))

    def test_zero_baseline_has_no_ratio(self):
        result = spikes.analyze(make_series([0, 0, 0, 0, 0, 0, 5]), today=TODAY)

        self.assertIsNone(result.ratio)

    def test_loud_needs_both_the_ratio_and_a_minimum_volume(self):
        big = spikes.analyze(make_series([10] * 6 + [30]), today=TODAY)
        tiny = spikes.analyze(make_series([1] * 6 + [3]), today=TODAY)

        self.assertTrue(spikes.is_loud(big, threshold=2.0, min_mentions=20))
        self.assertFalse(spikes.is_loud(tiny, threshold=2.0, min_mentions=20))


class ParseTests(unittest.TestCase):
    def test_accepts_class_and_identifier(self):
        self.assertEqual(
            spikes.parse_tickers("crypto:BTC, stock:AAPL"),
            [("crypto", "BTC"), ("stock", "AAPL")],
        )

    def test_rejects_bare_or_unknown_class(self):
        for text in ("BTC", "coin:BTC", "stock:", ""):
            with self.subTest(text=text), self.assertRaises(ValueError):
                spikes.parse_tickers(text)


class MainTests(unittest.TestCase):
    def run_main(self, argv, opener=None, key="test-key"):
        out = io.StringIO()
        env = {"ASSETFEED_API_KEY": key} if key else {}
        with mock.patch.dict(os.environ, env, clear=True), contextlib.redirect_stdout(
            out
        ), contextlib.redirect_stderr(out):
            code = spikes.main(argv, opener=opener, today=TODAY)
        return code, out.getvalue()

    def routes(self):
        return {
            ("get_crypto_details", "BTC", None): {"symbol": "BTC", "slug": "bitcoin"},
            ("get_chart_data", "bitcoin", "mentions"): {
                "series": make_series([70, 70, 70, 70, 70, 70, 280])
            },
            ("get_chart_data", "bitcoin", "index"): {
                "series": make_series([71] * 7)
            },
            ("get_chart_data", "AAPL", "mentions"): {
                "series": make_series([140] * 7)
            },
            ("get_chart_data", "AAPL", "index"): http_error(
                422, {"success": False, "error": {"message": "no data"}}
            ),
        }

    def test_live_run_ranks_loud_first_and_sends_the_key_as_bearer(self):
        opener = FakeOpener(self.routes())

        code, out = self.run_main(["--tickers", "stock:AAPL,crypto:BTC"], opener)

        self.assertEqual(code, 0, out)
        self.assertLess(out.index("BTC"), out.index("AAPL"))
        self.assertRegex(out, r"BTC\s+280\s+70\s+4\.0x\s+LOUD\s+71")
        self.assertRegex(out, r"AAPL\s+140\s+140\s+1\.0x\s+-\s+n/a")
        self.assertNotIn("test-key", out)
        for request in opener.requests:
            self.assertEqual(request.get_header("Authorization"), "Bearer test-key")
            self.assertTrue(
                request.full_url.startswith("https://api.assetfeed.com/api/v2/")
            )
            self.assertNotIn("test-key", request.full_url)
        charts = [r for r in opener.requests if "get_chart_data" in r.full_url]
        for request in charts:
            self.assertIn("days=7", request.full_url)
        self.assertIn((TODAY - timedelta(days=2)).isoformat(), out)

    def test_there_is_no_option_to_ask_for_a_longer_history(self):
        with self.assertRaises(SystemExit):
            self.run_main(["--tickers", "stock:AAPL", "--days", "30"], FakeOpener({}))

    def test_no_mood_skips_the_index_requests(self):
        opener = FakeOpener(self.routes())

        code, _ = self.run_main(["--tickers", "stock:AAPL", "--no-mood"], opener)

        self.assertEqual(code, 0)
        self.assertEqual(len(opener.requests), 1)

    def test_missing_key_explains_and_makes_no_request(self):
        opener = FakeOpener({})

        code, out = self.run_main(["--tickers", "stock:AAPL"], opener, key=None)

        self.assertEqual(code, 2)
        self.assertIn("ASSETFEED_API_KEY", out)
        self.assertEqual(opener.requests, [])

    def test_ticker_without_data_is_reported_and_the_rest_still_run(self):
        routes = self.routes()
        routes[("get_chart_data", "NOPE", "mentions")] = http_error(
            422, {"success": False, "error": {"message": "no mentions for NOPE"}}
        )

        code, out = self.run_main(
            ["--tickers", "stock:NOPE,stock:AAPL", "--no-mood"], FakeOpener(routes)
        )

        self.assertEqual(code, 0)
        self.assertIn("no mentions for NOPE", out)
        self.assertRegex(out, r"AAPL\s+140")

    def test_exhausted_quota_stops_the_run(self):
        error = http_error(
            429,
            {
                "success": False,
                "error": {
                    "code": "credits_exhausted",
                    "message": "Out of quota",
                    "resets_at": "2026-04-01T00:00:00Z",
                },
            },
        )
        opener = FakeOpener({("get_chart_data", "AAPL", "mentions"): error})

        code, out = self.run_main(["--tickers", "stock:AAPL,stock:MSFT"], opener)

        self.assertEqual(code, 1)
        self.assertIn("2026-04-01T00:00:00Z", out)
        self.assertEqual(len(opener.requests), 1)

    def test_redirects_are_not_followed_so_the_key_stays_on_one_host(self):
        handler = spikes.NoRedirect()

        self.assertIsNone(
            handler.redirect_request(None, None, 302, "Found", {}, "https://example.invalid")
        )

    def test_demo_needs_no_key_and_no_network(self):
        opener = FakeOpener({})

        code, out = self.run_main(["--demo"], opener, key=None)

        self.assertEqual(code, 0, out)
        self.assertEqual(opener.requests, [])
        self.assertIn("made-up", out)
        self.assertIn("LOUD", out)


if __name__ == "__main__":
    unittest.main()
