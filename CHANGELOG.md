# Changelog

All notable changes to this project will be documented in this file.

## [0.1.0] - 2026-12-06

### Added
- First build: poll of 8 public ZANO price feeds (freedomdollar
  dashboard, ZanoStats headline, ZanoStats exchanges, Trade pair 643,
  Trade pair 745, Trade order book 643, CoinGecko, FreedomSwap rates).
- Core divergence (dashboard, headline, Trade-implied, CoinGecko,
  FreedomSwap zanoPrice and bestAsk) plus full range including
  per-exchange points; upper/lower cluster reporting.
- Staleness per value from its source timestamp (STALE over 1 hour);
  stale values excluded from divergence and never used for alerts.
- Graceful degradation: headline dead still leaves divergence from
  Trade-implied and FreedomSwap bestAsk.
- Coverage sensitivity table (reserves ZANO x each live price /
  circulating fUSD).
- BTCX cross-check (Trade-implied vs ZanoStats, gap ratio) plus the
  ZanoStats self-consistency check (fUSD tradeStats vs Trade 643 rate).
- Flat market vs stale feed classification for Trade pair 643.
- CLI: check (exit 0/2/1), history, report; append-only JSON lines
  history; static HTML report with SVG divergence chart.
- Transport: 6 retries with growing 1.5 s backoff, 60 s timeout,
  partial read treated as failure, retry only on 429/5xx.
- Tests: 30 stdlib unittest tests, mocked fetch, no live network.
