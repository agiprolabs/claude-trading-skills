---
name: arbitrum-quote-stress
description: >-
  Check how far a saved Arbitrum One ETH to native USDC swap estimate can fall
  before it misses the quoted minimum. Use for route comparisons, replaying
  adverse output changes or explaining a one-unit rounding difference.
license: MIT
metadata:
  author: bitpont
  version: "1.0.0"
  category: trading
---

# Stress an Arbitrum swap quote

## Overview

Two routes can offer similar estimates but protect different amounts. For each
route, compare hypothetical output drops of 25, 50 and 75 basis points (bps)
with that route's own minimum. The script also finds the largest whole-bps
drop that still meets the minimum.

## Prerequisites

Use Python 3.9 or later and run the commands from this skill's directory.
The script uses the standard library and runs offline. It needs no API key,
wallet or network access.

## Quick start

```bash
python3 scripts/stress.py --demo
```

The [historical sample](assets/quote.json) preserves the first route of a
0.01 ETH quote observed on 18 December 2026 at 15:24:47 UTC. LI.FI estimated
14.692401 USDC with a minimum of 14.618939 USDC.

| Output drop | Simulated USDC | Margin above or below minimum |
| ---: | ---: | ---: |
| 25 bps | 14.655669 | +0.036730 |
| 50 bps | 14.618938 | −0.000001 |
| 75 bps | 14.582207 | −0.036732 |

At 50 bps, the output misses the minimum by a single micro-USDC. Rounding
the display to cents would hide that difference. Check the boundary directly.

```bash
python3 scripts/stress.py --quote assets/quote.json --bps 49 50 51
```

## Use cases

### Compare routes for one input

1. Use a single saved snapshot. Check that the input, network, token addresses
   and observation time match across routes. Keep the time with your report.
2. Copy the fields shown in the sample to local JSON. The field names follow
   the `data.quote` object of Bitpont's `POST /api/v1/agent/risk/scenario`.
   Any source can supply these values. Omit wallet data, quote IDs and
   signing material. Never infer a missing minimum from a slippage setting.
3. Use `network` = `arbitrum` (chain 42161). Set `inputToken` to the zero
   address for native ETH and `outputToken` to the native USDC contract in
   the sample. WETH and bridged USDC.e are different assets.
4. Enter `inputAmount` in wei. For each item in `routes`, include `venue`,
   `quotedOut` and `minimum`. Both output amounts are in micro-USDC. Encode
   all amounts as positive integer strings. Pass the quote object alone to
   `--quote`, leaving out the surrounding API response.
5. Report each route's estimate, minimum, margin for each drop and largest
   whole-bps drop meeting the minimum. Flag missing gas and fee data. Avoid
   ranking routes by net value without comparable costs.

### Explain a boundary case

Use integer units throughout. For estimate `q`, minimum `m` and drop `d`
in basis points, the [script](scripts/stress.py) computes
`floor(q × (10000 − d) / 10000)`. The margin is this output minus `m`.
Equality meets the minimum. The largest whole-bps drop meeting the minimum
is `floor((q − m) × 10000 / q)`. For the sample it is 49 bps.

## Limits

These are hypothetical changes to the quoted output. The calculation holds
the input and minimum fixed. It neither models liquidity nor predicts fills.
It preserves costs already reflected in the estimate and makes no further
fee or gas adjustment. A saved quote may have expired. The script never
builds, signs or sends transactions. This analysis is not financial advice.

## References

- The [Bitpont API reference](https://www.bitpont.com/developers/api-reference/) documents the risk scenario endpoint.
- [Circle's USDC contract addresses](https://developers.circle.com/stablecoins/usdc-contract-addresses) identify native USDC on Arbitrum.
