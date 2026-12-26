---
name: nullclear-presign-guard
description: Pre-sign transaction firewall, EIP-712 permit & calldata decoder, stateful simulation, and multi-oracle honeypot/tax scanner across Base, Ethereum, Arbitrum, Optimism, Polygon, BSC, and Solana via NullClear
---

# NullClear Pre-Sign Guard

Non-custodial pre-execution safety check for on-chain trading agents. Call it **before** signing swaps, token approvals, EIP-712 permits, or Solana wire transactions to catch drainer approvals, honeypots, trap taxes, proxy upgrades, and reverting transactions.

**Base URL:** `https://api.nullclear.dev`  
**Chains:** `base`, `eth`, `arbitrum`, `optimism`, `polygon`, `bsc`, `solana`  
**Auth:** Zero-key free tier (10 requests/day/IP). Optional `NULLCLEAR_API_KEY` (`nc_live_...` Prepaid Pass) for higher limits.

## When to Use

- Right after quoting/building a swap or approval (e.g., after `dex-execution` Step 4, **before** Step 5 signing)
- Before interacting with an unfamiliar ERC-20, proxy contract, or Solana Token-2022 mint
- When debugging a reverted transaction or unwrapping nested Multicall3 / Universal Router / Safe calldata
- Before signing off-chain EIP-712 `Permit`, `Permit2`, or `Seaport` typed data

## Decision Logic & Exit Codes

The bundled CLI (`scripts/nullclear_guard.py`, stdlib-only Python) returns deterministic exit codes matching `recommendedAgentAction` so execution pipelines can gate signing automatically:

| `recommendedAgentAction` | Exit Code | Action |
|---|---|---|
| `EXECUTE_SAFE` | `0` | Safe to proceed |
| `CAUTION_HIGH_RISK` | `1` | Warn user and require explicit confirmation |
| `ABORT_DRAINER_APPROVAL` | `2` | Hard abort — unlimited approval or drainer signature |
| `ABORT_CRITICAL_TRAP` | `2` | Hard abort — honeypot, trap tax, or blacklist logic |
| `ABORT_WILL_REVERT` | `2` | Hard abort — simulation reverted |
| Request / input error | `3` | Do not sign blindly; inspect error output |

## CLI Usage

```bash
# 1. Pre-sign guard on an EVM transaction
python skills/nullclear-presign-guard/scripts/nullclear_guard.py guard \
  --chain base \
  --from 0x000000000000000000000000000000000000dEaD \
  --to 0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913 \
  --data 0x095ea7b30000000000000000000000001111111111111111111111111111111111111111ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff \
  --value 0x0

# 2. Pre-sign guard on a base64-encoded Solana wire transaction
python skills/nullclear-presign-guard/scripts/nullclear_guard.py guard \
  --chain solana \
  --transaction "<base64-wire-tx>"

# 3. Pre-sign guard on an EIP-712 typed-data payload
python skills/nullclear-presign-guard/scripts/nullclear_guard.py guard \
  --chain base \
  --typed-data-file permit.json

# 4. Token honeypot / tax / Token-2022 scan
python skills/nullclear-presign-guard/scripts/nullclear_guard.py scan \
  --chain base \
  --address 0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913

# 5. Proxy & bytecode risk inspection
python skills/nullclear-presign-guard/scripts/nullclear_guard.py inspect \
  --chain base \
  --address 0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913

# 6. Recursive calldata / custom revert decode
python skills/nullclear-presign-guard/scripts/nullclear_guard.py decode \
  --chain base \
  --input 0x095ea7b3...

# 7. Zero-cost schema preview (does not consume free-tier quota)
python skills/nullclear-presign-guard/scripts/nullclear_guard.py sample --endpoint guard
```

## Integrating With `dex-execution`

Insert a `guard` call between building the swap transaction (Step 4) and signing it (Step 5):

```python
import subprocess, sys

res = subprocess.run(
    [
        sys.executable,
        "skills/nullclear-presign-guard/scripts/nullclear_guard.py",
        "guard",
        "--chain", "solana",
        "--transaction", swap_tx_base64,
    ],
    capture_output=True,
    text=True,
)
if res.returncode == 2:
    raise RuntimeError(f"Blocked by NullClear firewall:\n{res.stdout}")
if res.returncode != 0:
    print(f"Review warning before signing:\n{res.stdout or res.stderr}")
```

## Caveats & Honest Limits

- Pre-sign simulation reflects the chain state at check time; MEV or state changes between simulation and inclusion can still alter outcomes.
- On-chain security consensus is a risk signal, not a guarantee against novel zero-day exploits or post-trade rug pulls.
- Unauthenticated calls share a 10 req/day/IP limit; production bots should pass `NULLCLEAR_API_KEY` or run against a self-configured override via `NULLCLEAR_API_URL`.

## References

- [`references/api_reference.md`](references/api_reference.md) — endpoints, payload schemas, decision actions, and signed EIP-712 receipt fields.
