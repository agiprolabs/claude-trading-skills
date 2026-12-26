#!/usr/bin/env python3
"""Stdlib-only CLI for NullClear pre-sign transaction firewall and token checks.

Supports:
  - guard   (POST /v1/guard)
  - scan    (GET  /v1/scan/:chain/:address)
  - inspect (GET  /v1/inspect/:chain/:address)
  - decode  (POST /v1/decode)
  - simulate (POST /v1/simulate)
  - sample  (GET  /v1/bazaar/<endpoint>?sample=1)

Exit codes:
  0 - EXECUTE_SAFE (or non-action informational query succeeded)
  1 - CAUTION_HIGH_RISK
  2 - ABORT_DRAINER_APPROVAL / ABORT_CRITICAL_TRAP / ABORT_WILL_REVERT
  3 - HTTP, timeout, or input validation error
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, Optional

DEFAULT_BASE_URL = "https://api.nullclear.dev"
DEFAULT_TIMEOUT_SECONDS = 15.0
SUPPORTED_CHAINS = ("base", "eth", "arbitrum", "optimism", "polygon", "bsc", "solana")
SAMPLE_ENDPOINTS = (
    "guard",
    "token-security",
    "token-verdict",
    "inspect",
    "due-diligence",
    "wallet-risk",
    "market-oracle",
)


class NullClearError(RuntimeError):
    """Raised when a NullClear API call fails or returns a non-2xx status."""


def action_exit_code(payload: Dict[str, Any]) -> int:
    """Map a NullClear `recommendedAgentAction` to a deterministic CLI exit code."""
    if payload.get("sample_preview"):
        return 0
    action = payload.get("recommendedAgentAction")
    if not action or action == "EXECUTE_SAFE":
        return 0
    if action == "CAUTION_HIGH_RISK":
        return 1
    if str(action).startswith("ABORT_"):
        return 2
    return 0


def build_headers(has_body: bool, api_key: Optional[str] = None) -> Dict[str, str]:
    """Construct HTTP headers, including Bearer auth only when provided."""
    headers = {"Accept": "application/json", "User-Agent": "claude-trading-skills/nullclear-presign-guard"}
    if has_body:
        headers["Content-Type"] = "application/json"
    token = (api_key if api_key is not None else os.environ.get("NULLCLEAR_API_KEY", "")).strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def request_json(
    path: str,
    method: str = "GET",
    body: Optional[Dict[str, Any]] = None,
    *,
    base_url: Optional[str] = None,
    api_key: Optional[str] = None,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
) -> Dict[str, Any]:
    """Call a NullClear endpoint and parse its JSON response."""
    root = (base_url or os.environ.get("NULLCLEAR_API_URL") or DEFAULT_BASE_URL).rstrip("/")
    url = f"{root}{path}"
    data = json.dumps(body).encode("utf-8") if method == "POST" else None
    req = urllib.request.Request(
        url,
        data=data,
        headers=build_headers(method == "POST", api_key=api_key),
        method=method,
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            parsed = {"raw": raw}

        if exc.code == 402:
            raise NullClearError(
                "HTTP 402: free tier limit reached (10 calls/day/IP) or paid endpoint. "
                "Set NULLCLEAR_API_KEY with an nc_live_... Prepaid Pass from "
                "https://api.nullclear.dev/v1/pass/buy."
            ) from exc
        detail = parsed.get("error") if isinstance(parsed, dict) else raw
        raise NullClearError(f"HTTP {exc.code}: {detail or exc.reason}") from exc
    except urllib.error.URLError as exc:
        raise NullClearError(f"Network error calling {url}: {exc.reason}") from exc


def build_guard_payload(args: argparse.Namespace) -> Dict[str, Any]:
    """Build the JSON request body for `POST /v1/guard`."""
    payload: Dict[str, Any] = {"chain": args.chain}
    if args.from_address:
        payload["from"] = args.from_address
    if args.to:
        payload["to"] = args.to
    if args.data:
        payload["data"] = args.data
    if args.value is not None:
        payload["value"] = args.value
    if args.transaction:
        payload["transaction"] = args.transaction
    if args.typed_data_file:
        with open(args.typed_data_file, "r", encoding="utf-8") as fh:
            payload["typedData"] = json.load(fh)

    if not any(k in payload for k in ("to", "transaction", "typedData")):
        raise ValueError("Provide at least one of --to, --transaction, or --typed-data-file.")
    return payload


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="NullClear pre-sign transaction firewall & token scanner CLI"
    )
    parser.add_argument("--base-url", default=None, help=f"Override API base URL (default: {DEFAULT_BASE_URL})")
    parser.add_argument("--api-key", default=None, help="Optional NullClear Prepaid Pass (nc_live_...)")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT_SECONDS, help="Request timeout in seconds")

    sub = parser.add_subparsers(dest="command", required=True)

    p_guard = sub.add_parser("guard", help="Run 1-call pre-sign transaction / EIP-712 / Solana wire guard")
    p_guard.add_argument("--chain", choices=SUPPORTED_CHAINS, default="base")
    p_guard.add_argument("--from", dest="from_address", default=None, help="Caller EVM address")
    p_guard.add_argument("--to", default=None, help="Target EVM contract address")
    p_guard.add_argument("--data", default=None, help="Hex-encoded EVM calldata")
    p_guard.add_argument("--value", default=None, help="Wei value (hex or decimal string)")
    p_guard.add_argument("--transaction", default=None, help="Base64-encoded Solana wire transaction")
    p_guard.add_argument("--typed-data-file", default=None, help="Path to JSON file containing EIP-712 typedData")

    p_scan = sub.add_parser("scan", help="Scan token honeypot/tax/Token-2022 consensus")
    p_scan.add_argument("--chain", choices=SUPPORTED_CHAINS, default="base")
    p_scan.add_argument("--address", required=True, help="Token contract or Solana mint address")

    p_inspect = sub.add_parser("inspect", help="Inspect proxy implementation, Sourcify v2 ABI, and CFG flags")
    p_inspect.add_argument("--chain", choices=SUPPORTED_CHAINS, default="base")
    p_inspect.add_argument("--address", required=True, help="Contract address")

    p_decode = sub.add_parser("decode", help="Decode calldata, EIP-712, Solana wire tx, or custom revert")
    p_decode.add_argument("--chain", choices=SUPPORTED_CHAINS, default="base")
    p_decode.add_argument("--input", required=True, help="Hex calldata, revert data, or base64 Solana tx")

    p_sim = sub.add_parser("simulate", help="Stateful pre-flight transaction simulation")
    p_sim.add_argument("--chain", choices=SUPPORTED_CHAINS, default="base")
    p_sim.add_argument("--from", dest="from_address", default=None, help="Caller EVM address")
    p_sim.add_argument("--to", default=None, help="Target EVM contract address")
    p_sim.add_argument("--data", default=None, help="Hex-encoded EVM calldata")
    p_sim.add_argument("--value", default=None, help="Wei value (hex or decimal string)")
    p_sim.add_argument("--transaction", default=None, help="Base64-encoded Solana wire transaction")

    p_sample = sub.add_parser("sample", help="Fetch zero-cost redacted schema preview")
    p_sample.add_argument("--endpoint", choices=SAMPLE_ENDPOINTS, default="guard")

    return parser


def run_cli(argv: Optional[list[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "guard":
            payload = build_guard_payload(args)
            result = request_json(
                "/v1/guard",
                method="POST",
                body=payload,
                base_url=args.base_url,
                api_key=args.api_key,
                timeout=args.timeout,
            )
        elif args.command == "scan":
            chain = urllib.parse.quote(args.chain, safe="")
            addr = urllib.parse.quote(args.address.strip(), safe="")
            result = request_json(
                f"/v1/scan/{chain}/{addr}",
                base_url=args.base_url,
                api_key=args.api_key,
                timeout=args.timeout,
            )
        elif args.command == "inspect":
            chain = urllib.parse.quote(args.chain, safe="")
            addr = urllib.parse.quote(args.address.strip(), safe="")
            result = request_json(
                f"/v1/inspect/{chain}/{addr}",
                base_url=args.base_url,
                api_key=args.api_key,
                timeout=args.timeout,
            )
        elif args.command == "decode":
            result = request_json(
                "/v1/decode",
                method="POST",
                body={"chain": args.chain, "input": args.input},
                base_url=args.base_url,
                api_key=args.api_key,
                timeout=args.timeout,
            )
        elif args.command == "simulate":
            body: Dict[str, Any] = {"chain": args.chain}
            if args.from_address:
                body["from"] = args.from_address
            if args.to:
                body["to"] = args.to
            if args.data:
                body["data"] = args.data
            if args.value is not None:
                body["value"] = args.value
            if args.transaction:
                body["transaction"] = args.transaction
            if not body.get("to") and not body.get("transaction"):
                raise ValueError("Provide --to or --transaction for simulate.")
            result = request_json(
                "/v1/simulate",
                method="POST",
                body=body,
                base_url=args.base_url,
                api_key=args.api_key,
                timeout=args.timeout,
            )
        elif args.command == "sample":
            result = request_json(
                f"/v1/bazaar/{args.endpoint}?sample=1",
                base_url=args.base_url,
                api_key=args.api_key,
                timeout=args.timeout,
            )
        else:
            raise ValueError(f"Unknown command: {args.command}")
    except (NullClearError, ValueError, OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, indent=2), file=sys.stderr)
        return 3

    print(json.dumps(result, indent=2))
    return action_exit_code(result)


if __name__ == "__main__":
    raise SystemExit(run_cli())
