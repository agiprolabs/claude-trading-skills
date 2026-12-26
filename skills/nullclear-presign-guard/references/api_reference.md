# NullClear API Reference

Base URL: `https://api.nullclear.dev`

## Supported Chains

`base`, `eth`, `arbitrum`, `optimism`, `polygon`, `bsc`, `solana`

## Core Forensic Endpoints

| Method & Path | Purpose |
|---|---|
| `POST /v1/guard` | 1-call composite pre-sign firewall (recursive calldata/EIP-712/Solana wire decode + simulation + touched-token honeypot scan + EIP-712 signed receipt) |
| `GET /v1/scan/:chain/:address` | Multi-oracle token security consensus, buy/sell taxes, proxy flag, Token-2022/mint/freeze checks |
| `GET /v1/inspect/:chain/:address` | EIP-1967/1822/Beacon/Diamond/Safe proxy resolution, Sourcify v2 ABI selectors, CFG opcode flags (`hasSelfDestruct`, `hasDelegateCall`) |
| `POST /v1/decode` | Recursive Multicall3 / Universal Router / Safe calldata unwrapping, EIP-712 Permit auditing, Solana wire tx parsing, custom revert decoding |
| `POST /v1/simulate` | Stateful EVM `eth_simulateV1` (supports `stateOverrides`, multi-tx bundles, `Transfer`/`Approval` asset diffs) & Solana `simulateTransaction` |
| `GET /v1/bazaar/<endpoint>?sample=1` | Zero-cost redacted JSON schema preview (no free-tier quota consumed) |

## Authentication & Rate Limits

- **Free tier:** 10 requests/day/IP across `/v1/guard`, `/v1/scan`, `/v1/inspect`, `/v1/decode`, and `/v1/simulate` with zero headers.
- **Prepaid Pass (`nc_live_...`):** Pass `Authorization: Bearer <key>` (or set `NULLCLEAR_API_KEY`). Mint via `POST https://api.nullclear.dev/v1/pass/buy`.
- **x402 v2 settlement:** On HTTP 402, paid endpoints return EIP-3009 USDC on Base (`eip155:8453`) payment instructions.

## Key `/v1/guard` Response Fields

- `recommendedAgentAction`: `EXECUTE_SAFE`, `CAUTION_HIGH_RISK`, `ABORT_DRAINER_APPROVAL`, `ABORT_CRITICAL_TRAP`, or `ABORT_WILL_REVERT`
- `guardType`: e.g. `EVM_TX_GUARD`
- `willRevert`: boolean
- `estimatedGas`: integer (EVM)
- `assetDiffs`: list of token transfer/approval diffs with `isUnlimited`
- `warnings`: machine-readable warning codes (e.g. `UNLIMITED_APPROVAL_DETECTED`)
- `touchedTokenVerdicts`: per-token honeypot and tax summaries
- `provenance.attestationSha256`: SHA-256 digest of the guard verdict
- `signedReceipt`: optional decision-time EIP-712 receipt signed by NullClear's published arbiter wallet (`/.well-known/agent.json`)
