#!/usr/bin/env python3
"""Replay adverse output changes on a saved Arbitrum ETH to USDC quote."""

import argparse
import json
import re
from pathlib import Path
from typing import Iterable


ETH = "0x" + "0" * 40
USDC = "0xaf88d065e77c8cc2239327c5edb3a432268e5831"
BPS = 10_000
DEMO = Path(__file__).resolve().parents[1] / "assets" / "quote.json"


def units(value: object, field: str) -> int:
    """Parse a positive, unscaled token amount without any floating point."""
    if not isinstance(value, str) or not re.fullmatch(r"[1-9][0-9]{0,77}", value):
        raise ValueError(f"{field} must be a positive integer string in base units")
    number = int(value)
    if number >= 2**256:
        raise ValueError(f"{field} exceeds uint256")
    return number


def display(amount: int, decimals: int = 6) -> str:
    """Place the decimal point exactly, including on negative margins."""
    whole, fraction = divmod(abs(amount), 10**decimals)
    return f"{'-' if amount < 0 else ''}{whole}.{fraction:0{decimals}d}"


def stress(quoted: int, minimum: int, drop: int) -> tuple[int, int]:
    """Round output down to micro-USDC and return it and its signed margin."""
    if not 0 < minimum <= quoted:
        raise ValueError("minimum must be positive and no greater than quotedOut")
    if type(drop) is not int or not 0 <= drop <= BPS:
        raise ValueError("each drop must be a whole number from 0 to 10000 bps")
    output = quoted * (BPS - drop) // BPS
    return output, output - minimum


def report(quote: object, drops: Iterable[int] = (25, 50, 75)) -> str:
    """Check all routes against their own minimums before reporting results."""
    if not isinstance(quote, dict) or quote.get("network") != "arbitrum":
        raise ValueError("expected an Arbitrum quote object")
    if (
        str(quote.get("inputToken")).lower() != ETH
        or str(quote.get("outputToken")).lower() != USDC
    ):
        raise ValueError("expected native ETH to native USDC on Arbitrum One")
    amount = units(quote.get("inputAmount"), "inputAmount")
    routes = quote.get("routes")
    if not isinstance(routes, list) or not routes:
        raise ValueError("expected at least one route")
    scenarios = tuple(drops)
    if not scenarios:
        raise ValueError("expected at least one drop")

    eth = display(amount, 18).rstrip("0").rstrip(".")
    lines = [
        f"Arbitrum One | {eth} ETH to USDC",
        "Offline scenarios. Gas excluded. No live price or execution check.",
    ]
    for i, route in enumerate(routes, 1):
        if not isinstance(route, dict):
            raise ValueError(f"route {i} must be an object")
        venue = route.get("venue")
        if not isinstance(venue, str) or not re.fullmatch(r"[A-Za-z0-9][ -~]{0,63}", venue):
            raise ValueError(f"invalid venue for route {i}")
        quoted = units(route.get("quotedOut"), "quotedOut")
        minimum = units(route.get("minimum"), "minimum")
        lines.append(f"\n{i}. {venue} | estimate {display(quoted)} | minimum {display(minimum)} USDC")
        lines.append("Drop (bps)     Output USDC     Margin USDC   Against minimum")
        for drop in scenarios:
            output, margin = stress(quoted, minimum, drop)
            status = "below" if margin < 0 else "above"
            if margin == 0:
                status = "equal"
            lines.append(f"{drop:>10} {display(output):>15} {display(margin):>15}   {status}")
        # floor(q * (10000 - d) / 10000) >= m iff q * d <= (q - m) * 10000.
        limit = (quoted - minimum) * BPS // quoted
        lines.append(f"Largest whole-bps drop meeting this minimum: {limit} bps")
    return "\n".join(lines)


def main() -> None:
    """Read one local snapshot. No network, credentials or wallet required."""
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--demo", action="store_true", help="use the bundled historical sample")
    source.add_argument("--quote", type=Path, help="local JSON file with a single saved quote")
    parser.add_argument("--bps", type=int, nargs="+", default=[25, 50, 75],
                        help="adverse output changes in whole basis points")
    args = parser.parse_args()
    path = DEMO if args.demo else args.quote
    try:
        result = report(json.loads(path.read_text(encoding="utf-8")), args.bps)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    if args.demo:
        print("Historical sample | 2026-12-18 15:24:47 UTC | first route only")
    print(result)


if __name__ == "__main__":
    main()
