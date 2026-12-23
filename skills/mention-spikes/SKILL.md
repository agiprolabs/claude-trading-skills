---
name: mention-spikes
description: >-
  Find which coins, stocks or ETFs in a watchlist got unusually loud on the
  latest day of data compared with the days before it, with a bullish/bearish
  reading next to each. Use when the user asks what is suddenly being talked
  about, wants an attention check on a list of tickers, or asks whether chatter
  about an asset is above its recent level. Data is not live.
license: MIT
metadata:
  author: AssetFeed
  version: "1.0.0"
  category: trading
---

# Mention Spikes

A ticker with 500 mentions a day may be quiet for Bitcoin and very loud for a
small stock. This skill compares each ticker only with itself: the latest day of
mentions against the median of the days before it, within the last 7 days.

The data is not live. The latest day can be the day before yesterday, and the
report prints which day each line is about.

## Prerequisites

- Python 3.9+, no packages to install
- For live data, an [AssetFeed API key](https://assetfeed.com/api-keys?utm_source=github&utm_medium=pr&utm_campaign=integrations&utm_content=claude-trading-skills) in the
  environment variable `ASSETFEED_API_KEY`
- `--demo` needs neither a key nor a network connection

## Quick Start

```bash
# Saved sample with made-up numbers
python scripts/mention_spikes.py --demo

# Your own list (the key is read from the environment)
export ASSETFEED_API_KEY="your-key"
python scripts/mention_spikes.py --tickers crypto:BTC,crypto:solana,stock:AAPL,etf:SPY
```

Demo output:

```
DEMO: made-up numbers from assets/demo_mentions.json, not real data.

TICKER            LATEST    NORMAL   RATIO  FLAG   MOOD  DAY
SOL                  655       202    3.2x  LOUD     61  2026-02-01
TSLA                 790       315    2.5x  LOUD     39  2026-02-01
AAPL                 158       149    1.1x  -        50  2026-02-01
BTC                  930       898    1.0x  -        57  2026-02-01
```

Tickers are written `class:identifier`. Classes: `crypto`, `stock`, `etf`,
`forex`, `commodity`. Coins take a symbol (`BTC`) or a slug (`bitcoin`), stocks
and ETFs a ticker, forex a pair (`EUR-USD`), commodities a slug.

| Option | Default | Meaning |
|--------|---------|---------|
| `--threshold` | 2.0 | Ratio from which a ticker is flagged `LOUD` |
| `--min-mentions` | 20 | A latest day with fewer mentions is never flagged |
| `--no-mood` | off | Skip the Sentiment Index request |

## How It Is Calculated

1. Daily mention counts for 7 days come from `get_chart_data` with
   `kind=mentions`.
2. The latest day is the last one that arrived. The current UTC day is dropped
   if present, because it is not over.
3. A day with no value is skipped, not treated as zero. At least three days
   before the latest one are needed.
4. `ratio = latest day / median of the days before it`. The median keeps one old
   spike from hiding a new one.
5. `MOOD` is the average Sentiment Index (`kind=index`) over the same days,
   from 0 (very bearish) to 100 (very bullish), or `n/a` when there is none.

Each ticker makes one request, plus one for the mood and one to look up a coin
symbol.

See the [API documentation](https://assetfeed.com/market-data/api?utm_source=github&utm_medium=pr&utm_campaign=integrations&utm_content=claude-trading-skills) for the
endpoints.

## Use Cases

- A quick check of a watchlist for unusual attention
- Deciding which assets to read up on first
- Adding context before running `sentiment-analysis` on a single asset

## Limitations

- Attention is not direction: a spike can come from good or bad news, or from
  bots and promotion.
- The normal level rests on at most six days, so treat it as a rough guide.
- Weekends differ from weekdays, especially for stocks.
- Not a live feed: the latest day can be the day before yesterday.
- No prices are involved.
- Not financial advice and not a trading signal.

## Files

- `scripts/mention_spikes.py` — fetches the series and prints the report
- `assets/demo_mentions.json` — made-up sample used by `--demo`
