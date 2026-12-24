#!/usr/bin/env python3
"""Find the tickers that got unusually loud compared with their own recent days.

For each ticker the latest day of mention counts is divided by the median of the
days before it, within the last 7 days. A Sentiment Index average for the same
days (0 = very bearish, 100 = very bullish) is shown next to it. The data is not
live: the latest day can be the day before yesterday.

Data: AssetFeed market data API, https://assetfeed.com/market-data/api?utm_source=github&utm_medium=pr&utm_campaign=integrations&utm_content=claude-trading-skills

Usage:
    python scripts/mention_spikes.py --demo                 # Saved sample, no key
    export ASSETFEED_API_KEY=...                            # Needed for live data
    python scripts/mention_spikes.py --tickers crypto:BTC,crypto:solana,stock:AAPL

Dependencies: none (standard library only).
"""

from __future__ import annotations

import argparse
import http.client
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from statistics import median
from typing import Any, Optional


API_BASE = "https://api.assetfeed.com/api/v2"
KEY_ENV = "ASSETFEED_API_KEY"
ASSET_CLASSES = ("crypto", "stock", "etf", "forex", "commodity")
DEMO_PATH = Path(__file__).resolve().parents[1] / "assets" / "demo_mentions.json"
REQUEST_TIMEOUT = 20.0
WINDOW_DAYS = 7  # history requested and compared
MIN_EARLIER_DAYS = 3
MAX_VALUE = 1e12  # anything above, below zero or not a number is not a reading


@dataclass
class Spike:
    """Latest day of mentions measured against the days before it."""

    latest: int
    normal_day: float
    ratio: Optional[float]  # None when the normal day is zero
    earlier_days: int  # number of earlier days used
    day: date


@dataclass
class Row:
    """One line of the report."""

    ticker: str
    spike: Spike
    mood: Optional[float]


class ApiError(Exception):
    """A request failed. ``fatal`` means further requests would fail too."""

    def __init__(self, message: str, fatal: bool = False) -> None:
        super().__init__(message)
        self.fatal = fatal


# ── Calculation ─────────────────────────────────────────────────────


def daily_values(series: list[dict], today: date) -> dict[date, float]:
    """Map day to value, skipping unusable values and the unfinished current day."""
    values: dict[date, float] = {}
    for point in series:
        day = date.fromisoformat(point["date"][:10])
        value = point["value"]
        # NaN and infinity fail this comparison too.
        if day < today and value is not None and 0 <= value <= MAX_VALUE:
            values[day] = value
    return values


def window_values(values: dict[date, float], end: date) -> list[float]:
    """Values of the ``WINDOW_DAYS`` days that end at ``end``, oldest first."""
    days = (end - timedelta(days=i) for i in reversed(range(WINDOW_DAYS)))
    return [values[day] for day in days if day in values]


def analyze(series: list[dict], today: date) -> Optional[Spike]:
    """Compare the latest day that has data with the median of the days before it.

    The latest day is whatever arrived last, which need not be yesterday.
    Missing days are skipped rather than counted as zero. Returns None with
    fewer than ``MIN_EARLIER_DAYS`` earlier days.
    """
    values = daily_values(series, today)
    if not values:
        return None
    end = max(values)

    *earlier, latest = window_values(values, end)
    if len(earlier) < MIN_EARLIER_DAYS:
        return None

    normal = median(earlier)
    return Spike(
        latest=int(latest),
        normal_day=normal,
        ratio=latest / normal if normal else None,
        earlier_days=len(earlier),
        day=end,
    )


def window_mood(series: list[dict], today: date, end: date) -> Optional[float]:
    """Average Sentiment Index over the same days as the mentions."""
    found = window_values(daily_values(series, today), end)
    return sum(found) / len(found) if found else None


def is_loud(spike: Spike, threshold: float, min_mentions: int) -> bool:
    """Loud means far above normal and not just a handful of mentions."""
    if spike.latest < min_mentions:
        return False
    return spike.ratio is None or spike.ratio >= threshold


def parse_tickers(text: str) -> list[tuple[str, str]]:
    """Parse ``class:identifier`` pairs separated by commas."""
    tickers = []
    for item in filter(None, (part.strip() for part in text.split(","))):
        asset_class, _, identifier = item.partition(":")
        if asset_class.lower() not in ASSET_CLASSES or not identifier:
            raise ValueError(
                f"Bad ticker '{item}'. Write class:identifier, class being one of "
                f"{', '.join(ASSET_CLASSES)} (for example crypto:BTC or stock:AAPL)."
            )
        tickers.append((asset_class.lower(), identifier))
    if not tickers:
        raise ValueError("No tickers given.")
    return tickers


# ── API ─────────────────────────────────────────────────────────────


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Refuse redirects so the Authorization header never reaches another host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def api_get(opener: Any, key: str, endpoint: str, params: dict) -> Any:
    """GET one endpoint and return the ``data`` part of the response."""
    request = urllib.request.Request(
        f"{API_BASE}/{endpoint}?{urllib.parse.urlencode(params)}",
        headers={
            "Authorization": f"Bearer {key}",
            "Accept": "application/json",
            "User-Agent": "mention-spikes-skill/1.0",
        },
    )
    try:
        with opener.open(request, timeout=REQUEST_TIMEOUT) as response:
            body = json.load(response)
        if not body["success"]:
            raise ApiError("The API reported a failure")
        return body["data"]
    except urllib.error.HTTPError as exc:
        try:
            error = json.load(exc)["error"]
            message = str(error.get("message", ""))[:200]
            if error.get("resets_at"):
                message += f" (resets at {error['resets_at']})"
        except (
            OSError,
            http.client.HTTPException,
            ValueError,
            KeyError,
            TypeError,
            AttributeError,
        ):
            message = str(exc.reason)
        raise ApiError(
            f"HTTP {exc.code}: {message}", fatal=exc.code in (401, 403, 429)
        ) from exc
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError) as exc:
        raise ApiError(f"Request failed: {exc}") from exc


def fetch_row(
    opener: Any,
    key: str,
    asset_class: str,
    identifier: str,
    today: date,
    with_mood: bool,
) -> Optional[Row]:
    """Fetch one ticker. Returns None when there is not enough history."""
    asked = identifier
    # Look up a symbol such as BTC first; the chart endpoint takes the symbol found.
    if asset_class == "crypto" and identifier.isupper():
        details = api_get(opener, key, "get_crypto_details", {"identifier": identifier})
        asked = details["symbol"]

    params = {"class": asset_class, "identifier": asked, "days": WINDOW_DAYS}
    mentions = api_get(opener, key, "get_chart_data", {**params, "kind": "mentions"})
    spike = analyze(mentions["series"], today)
    if spike is None:
        return None

    mood = None
    if with_mood:
        try:
            index = api_get(opener, key, "get_chart_data", {**params, "kind": "index"})
            mood = window_mood(index["series"], today, spike.day)
        except ApiError as exc:
            if exc.fatal:
                raise
    return Row(identifier, spike, mood)


# ── Report ──────────────────────────────────────────────────────────


def print_report(rows: list[Row], threshold: float, min_mentions: int) -> None:
    """Loud tickers first, then by ratio."""

    def order(row: Row) -> tuple:
        ratio = float("inf") if row.spike.ratio is None else row.spike.ratio
        return (not is_loud(row.spike, threshold, min_mentions), -ratio)

    print(
        f"\n{'TICKER':<14}{'LATEST':>10}{'NORMAL':>10}{'RATIO':>8}"
        f"  {'FLAG':<6}{'MOOD':>5}  DAY"
    )
    for row in sorted(rows, key=order):
        spike = row.spike
        ratio = "-" if spike.ratio is None else f"{spike.ratio:.1f}x"
        flag = "LOUD" if is_loud(spike, threshold, min_mentions) else "-"
        mood = "n/a" if row.mood is None else f"{row.mood:.0f}"
        print(
            f"{row.ticker:<14}{spike.latest:>10}{spike.normal_day:>10.0f}{ratio:>8}"
            f"  {flag:<6}{mood:>5}  {spike.day.isoformat()}"
        )
    print(
        f"\nLOUD: at least {threshold:g}x the median earlier day and "
        f"{min_mentions}+ mentions."
        "\nMOOD: Sentiment Index over the same days, 0 very bearish to 100 very bullish."
        "\nAttention data only. Not financial advice and not a trading signal."
    )


def run_demo(threshold: float, min_mentions: int, with_mood: bool) -> int:
    """Run the same calculation on the saved sample."""
    sample = json.loads(DEMO_PATH.read_text(encoding="utf-8"))
    print("DEMO: made-up numbers from assets/demo_mentions.json, not real data.")
    rows = []
    for asset in sample["assets"]:
        last = date.fromisoformat(asset["mentions"][-1]["date"])
        today = last + timedelta(days=1)
        spike = analyze(asset["mentions"], today)
        if spike is None:
            continue
        mood = window_mood(asset["index"], today, spike.day) if with_mood else None
        rows.append(Row(asset["ticker"], spike, mood))
    print_report(rows, threshold, min_mentions)
    return 0


def main(
    argv: Optional[list[str]] = None,
    opener: Any = None,
    today: Optional[date] = None,
) -> int:
    """Entry point. ``opener`` and ``today`` exist so tests can replace them."""
    parser = argparse.ArgumentParser(
        description="Which tickers got unusually loud on the latest day?"
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--tickers", help="e.g. crypto:BTC,crypto:solana,stock:AAPL")
    source.add_argument("--demo", action="store_true", help="use the saved sample")
    parser.add_argument("--threshold", type=float, default=2.0, help="default: 2.0")
    parser.add_argument("--min-mentions", type=int, default=20, help="default: 20")
    parser.add_argument(
        "--no-mood", action="store_true", help="skip the Sentiment Index requests"
    )
    args = parser.parse_args(argv)

    if args.demo:
        return run_demo(args.threshold, args.min_mentions, not args.no_mood)

    try:
        tickers = parse_tickers(args.tickers)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 2
    key = os.environ.get(KEY_ENV, "").strip()
    if not key:
        print(
            f"Set {KEY_ENV} to your AssetFeed API key, or try --demo.",
            file=sys.stderr,
        )
        return 2

    opener = opener or urllib.request.build_opener(NoRedirect)
    today = today or datetime.now(timezone.utc).date()
    rows: list[Row] = []
    stopped = False
    for asset_class, identifier in tickers:
        try:
            row = fetch_row(
                opener,
                key,
                asset_class,
                identifier,
                today,
                not args.no_mood,
            )
        except (ApiError, KeyError, TypeError, ValueError) as exc:
            print(f"{asset_class}:{identifier}: {exc}", file=sys.stderr)
            if getattr(exc, "fatal", False):
                stopped = True
                break
            continue
        if row is None:
            print(
                f"{asset_class}:{identifier}: not enough history "
                f"(needs at least {MIN_EARLIER_DAYS} days before the latest one).",
                file=sys.stderr,
            )
            continue
        rows.append(row)

    if rows:
        print_report(rows, args.threshold, args.min_mentions)
    return 1 if stopped or not rows else 0


if __name__ == "__main__":
    sys.exit(main())
