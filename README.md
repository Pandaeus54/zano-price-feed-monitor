# Zano Price-Feed and Oracle Consistency Monitor

Community monitoring tool for the Zano ecosystem. It polls the public
ZANO price feeds once per round and measures how much they disagree
with each other. No wallet, no API key, no sign-in, read-only against
public feeds. Stdlib-only Python, no dependencies.

## Why this exists

The official Zano feeds do not agree on the price of ZANO. The spike
(6 Dec 2026) proved it: freedomdollar dashboard $2.534 vs ZanoStats
headline $1.974, a 28.4% gap that held for 30+ minutes across two
independent fetch rounds. A second, larger gap exists for BTCX
(about 2.6x), and the fUSD coverage ratio moves from 0.73x to 0.57x
depending on which official price you use. This tool turns those
one-off findings into a repeatable monitor: every round records each
feed with its own source timestamp, flags stale data, and computes
the divergence from the feeds that are alive.

## Live status (latest round)

| Feed | Price | Source timestamp | Status |
| --- | --- | --- | --- |
| freedomdollar dashboard | $2.519 | 2026-12-06T07:06:13Z | live |
| ZanoStats headline | $1.972 | 2026-12-06T07:07:50Z (HTTP Date) | live |
| exchange:hotcoin | $2.64 | 2026-12-06T07:02:50Z | live |
| exchange:xt | $2.45 | 2026-12-06T07:02:50Z | live |
| exchange:biconomy | $2.49 | 2026-12-06T07:02:50Z | live |
| Trade-implied (pair 643) | $2.418 | 2026-12-06T07:05:20Z | live |
| CoinGecko | $2.52 | none (fetch time only) | live |
| FreedomSwap zanoPrice | $2.52 | none (fetch time only) | live |
| FreedomSwap bestAsk | $1.977 | none (fetch time only) | live |

Latest round: 2026-12-06T07:07:47Z. Core divergence 27.79%
(CoinGecko $2.520 vs ZanoStats headline $1.972). Full range 33.87%
(hotcoin $2.64 vs headline $1.972). Alert: yes, divergence over 5%.
Exit code of the live check: 2. See VERIFIKASI.md for the full
numbers and the known weaknesses.

## How each feed is fetched

| Feed | Method | Fields used | Source timestamp |
| --- | --- | --- | --- |
| freedomdollar dashboard | GET https://www.freedomdollar.com/ (HTML) | coverage, reserves USD/ZANO, ZANO price, circulating, minted, Last updated | Last updated, read as UTC (assumption, see below) |
| ZanoStats headline | POST https://api.zanostats.com/api/get-zano-price, body {} | data.zanoPrice.usd; tradeStats stored raw (BTCX/fUSD prices in ZANO units) | HTTP Date header only; the payload has no timestamp |
| ZanoStats exchanges | GET https://zanostats.com/api/exchange-market-data | per-exchange priceUsd, spreadPercentage, volumeUsd24h, updatedAt; fetchedAt; source CoinGecko | updatedAt per exchange (+ fetchedAt) |
| Trade pair 643 (fUSD/ZANO) | POST https://api.trade.zano.org/api/dex/get-pair, {"id": 643} | rate, high, low, volume, updatedAt | updatedAt |
| Trade pair 745 (BTCX/ZANO) | POST get-pair {"id": 745}; fallback get-pairs-page search "BTCX" (page 1-based, page 0 is rejected 400) | rate, updatedAt | updatedAt |
| Trade order book 643 | POST https://api.trade.zano.org/api/orders/get-page, {"pairId": 643} | per-order type, price, amount, status, createdAt, updatedAt | newest order updatedAt |
| CoinGecko | GET https://api.coingecko.com/api/v3/simple/price?ids=zano&vs_currencies=usd | zano.usd | none; staleness only from fetch time |
| FreedomSwap rates | GET https://freedomswap.com/api/rates | zanoPrice, buy, sell, zanoBestAsk, zanoBestBid, emergencyStop | none; staleness only from fetch time |

No other feeds are polled. Do not add a feed without writing the
reason in VERIFIKASI.md first.

## Divergence definition (explicit)

Collect one ZANO/USD point per live, non-stale feed value:

- dashboard price (upper cluster)
- ZanoStats headline (lower cluster)
- one point per exchange from the exchanges endpoint, labelled per
  exchange (upper cluster)
- Trade-implied = 1 / rate of pair 643 (fUSD per ZANO, converted to
  USD on the stated assumption that fUSD holds its $1 peg;
  FreedomSwap buy/sell are recorded alongside as the peg context)
  (lower cluster)
- CoinGecko (upper cluster)
- FreedomSwap zanoPrice AND zanoBestAsk as two separate points
  (upper and lower cluster)

Core divergence = (max - min) / min over the core points
(dashboard, headline, Trade-implied, CoinGecko, zanoPrice, bestAsk),
in percent. Full range = (max - min) / min over all live points
including exchanges. Two clusters are reported when they separate:
upper (dashboard, CoinGecko, zanoPrice, exchanges) and lower
(headline, Trade-implied, bestAsk). If the headline is dead, the
lower cluster is still represented by Trade-implied and bestAsk,
so divergence keeps being computed from the feeds that are alive.

## Staleness

Every value carries its source timestamp. Age = fetched_utc minus
source timestamp. Age over 1 hour (3600 seconds) is STALE. A STALE
value is excluded from divergence, never used for an alert, and
shown with its STALE flag instead of as current data.

Flat market vs stale feed: a rate that does not move while its
updatedAt stays fresh is a flat market (normal). A rate that does
not move while its updatedAt is old is a stale feed. The two are
distinguished by the source timestamp, never by the value alone.

## The six build conditions (from the spike report, binding)

1. Retry each feed up to 6x with backoff; a partial read is a
   failure, not data. A partial body is never parsed, even when the
   field sought sits before the cut point.
2. Every value is recorded with its source timestamp
   (dashboard_updated, updatedAt, fetchedAt, HTTP Date); stale data
   is flagged STALE and not used for alerts.
3. One dead feed never stops a run; divergence is computed from the
   feeds that are alive. When the headline is dead, the lower cluster
   is represented by Trade-implied and FreedomSwap bestAsk.
4. Never use the ZanoStats usd_24h_change field; change over time is
   computed from this monitor's own history.
5. Poll every 10-15 minutes (safe for the CoinGecko free tier);
   alert when divergence is over 5% or a feed is stale over 1 hour.
6. Distinguish "flat market" (rate steady + updatedAt fresh) from
   "stale feed" (updatedAt old).

## Usage

```bash
PYTHONPATH=src python3 -m zano_price_feed_monitor check --data-dir data
PYTHONPATH=src python3 -m zano_price_feed_monitor history --data-dir data
PYTHONPATH=src python3 -m zano_price_feed_monitor report --data-dir data
```

Or install it (`pip install .`) and use `zano-price-feed-monitor`.

`check` exit codes: 0 normal, 2 alert, 1 fatal (every feed dead,
or the round could not be saved). Poll every 10-15 minutes, for
example with cron; do not poll every minute (CoinGecko free tier).

`check` prints the price per feed with its source timestamp and
STALE flag, the divergence table, the coverage-per-price table, and
the BTCX section, then appends one record per round to
`data/history.jsonl`. `report` regenerates `data/report.html` from
history (round table, divergence trend chart, latest feed table).

## Coverage sensitivity

Reserves ZANO (dashboard) x each live ZANO price / circulating
fUSD (dashboard) = coverage per price. The table is printed every
round for the dashboard, CoinGecko, Trade-implied, and headline
prices, so the coverage ratio can be read at each official price.

## BTCX (secondary, low weight)

Pair 745 rate (ZANO per BTCX) x dashboard ZANO price = Trade-implied
BTCX USD. tradeStats BTCX price (in ZANO) x headline ZANO price =
ZanoStats BTCX USD (when the headline is dead, the CoinGecko price
is used instead, then the dashboard price, and the label records
which price was used). The gap ratio between the two is reported,
plus the ZanoStats self-consistency check: fUSD tradeStats price
(in ZANO) vs the live Trade 643 rate, in percent (spike: 22.4%).
Labelled low weight because volume is 0 on both sides: the gap is a
difference between two stale prices, not two live moving feeds.

## Limitations

- The dashboard "Last updated" stamp states no time zone; it is
  read as UTC. Supporting evidence: in spike round 1 the stamp
  (12/6/2026, 6:21:41 AM) was about one minute before the fetch,
  which only holds if the stamp is UTC. If the page ever states a
  zone, update the parser and this note.
- CoinGecko and FreedomSwap publish no source timestamp, so their
  staleness can only be measured from the monitor's own fetch time.
  A failed fetch there means dead, not stale.
- The ZanoStats headline bundle (~10.7 KB) is regularly truncated
  by the VM egress proxy at about 8.2-8.9 KB; retry alone does not
  always recover it. Graceful degradation (Trade-implied + bestAsk)
  is the mitigation, not a fix.
- The ZanoStats exchanges endpoint can serve a stale snapshot
  (4 days old in spike round 2) and go fresh again a minute later
  (cache flip-flop). The monitor flags it STALE; it never presents
  a stale snapshot as current data.
- The ZanoStats headline source is not labelled in the payload;
  it is presented as-is with that caveat.
- Trade-implied ZANO USD assumes fUSD = $1; FreedomSwap buy/sell
  (1.002 / 0.998 in the spike) are the peg context for that
  assumption.
- Nothing here is financial advice.

## Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests
```

Tests use stdlib unittest only, with fetch mocked; no live network
in tests. Fixtures reuse the spike raw snapshots where noted.
