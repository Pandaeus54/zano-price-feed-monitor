"""Divergence, staleness, coverage, and BTCX math.

DIVERGENCE DEFINITION (explicit, as required):
- Collect one ZANO/USD point per live, non-stale feed value:
  dashboard price, ZanoStats headline, one point per exchange from
  the exchanges endpoint (labelled per exchange), Trade-implied
  (1 / rate of pair 643, fUSD per ZANO, converted to USD on the
  stated assumption that fUSD holds its $1 peg; FreedomSwap buy/sell
  are recorded alongside as the peg context), CoinGecko, and
  FreedomSwap zanoPrice AND zanoBestAsk as two separate points.
- Core divergence = (max - min) / min over the core points: dashboard
  price, ZanoStats headline, Trade-implied, CoinGecko, and FreedomSwap
  zanoPrice and bestAsk. Per-exchange points extend the FULL RANGE
  instead: full range = (max - min) / min over all live points
  including exchanges. In spike round 1 the core was 28.4% (dashboard
  $2.534 vs headline $1.974) and the full range 36.8% (hotcoin $2.70
  vs headline $1.974).
- Two clusters are reported when they separate: the upper cluster
  (dashboard, CoinGecko, FreedomSwap zanoPrice, exchanges) and the
  lower cluster (headline, Trade-implied, FreedomSwap bestAsk).
- A STALE point is excluded from divergence and never triggers an
  alert; it is shown with its STALE flag instead.
- If the headline is dead, the lower cluster is still represented by
  Trade-implied and FreedomSwap bestAsk, so divergence keeps being
  computed from the feeds that are alive.

STALENESS: age = fetched_utc - source timestamp. Age over 1 hour
(3600 seconds) is STALE. Feeds with no source timestamp (CoinGecko,
FreedomSwap) have age 0 at fetch time and cannot go stale by age;
a failed fetch there means dead, not stale.

FLAT MARKET vs STALE FEED: a rate that does not move while its
updatedAt stays fresh is a flat market (normal). A rate that does
not move while its updatedAt is old is a stale feed. The two are
distinguished by the source timestamp, never by the value alone.
"""

import datetime

__all__ = [
    "ALERT_DIVERGENCE_PCT",
    "STALE_AFTER_SECONDS",
    "age_seconds",
    "btcx_section",
    "build_points",
    "classify_rate",
    "compute_divergence",
    "coverage_table",
    "evaluate_alerts",
    "is_stale",
    "parse_timestamp",
]

STALE_AFTER_SECONDS = 3600
ALERT_DIVERGENCE_PCT = 5.0


def parse_timestamp(value):
    """Parse an ISO-8601 string to an aware UTC datetime, or None."""
    if not value:
        return None
    try:
        dt = datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    return dt.astimezone(datetime.timezone.utc)


def age_seconds(source_timestamp, fetched_dt):
    """Age of a value in seconds; 0 when there is no source timestamp."""
    source_dt = parse_timestamp(source_timestamp)
    if source_dt is None:
        return 0.0
    return (fetched_dt - source_dt).total_seconds()


def is_stale(source_timestamp, fetched_dt):
    """True when the source timestamp is more than 1 hour old."""
    return age_seconds(source_timestamp, fetched_dt) > STALE_AFTER_SECONDS


def _point(label, price, source_timestamp, fetched_dt, cluster):
    """Build one divergence point with its staleness flag."""
    age = age_seconds(source_timestamp, fetched_dt)
    return {
        "label": label,
        "price": price,
        "source_timestamp": source_timestamp,
        "age_seconds": age,
        "stale": age > STALE_AFTER_SECONDS,
        "cluster": cluster,
    }


def build_points(raw):
    """Build divergence points from a raw round (see fetch.collect_round).

    Returns a list of point dicts, including STALE ones (flagged, so
    callers can show them) and excluding dead feeds (no point at all).
    """
    fetched_dt = parse_timestamp(raw["fetched_utc"])
    feeds = raw["feeds"]
    points = []

    dash = feeds.get("dashboard", {})
    if dash.get("status") == "ok":
        parsed = dash["parsed"]
        points.append(_point("dashboard", parsed["zano_price_usd"],
                             dash.get("source_timestamp"), fetched_dt, "upper"))

    head = feeds.get("headline", {})
    if head.get("status") == "ok":
        points.append(_point("ZanoStats headline", head["parsed"]["zano_usd"],
                             head.get("source_timestamp"), fetched_dt, "lower"))

    exch = feeds.get("exchanges", {})
    if exch.get("status") == "ok":
        for entry in exch["parsed"]["exchanges"]:
            points.append(_point("exchange:%s" % entry["exchange"],
                                 entry["price_usd"], entry.get("updated_at"),
                                 fetched_dt, "upper"))

    trade = feeds.get("trade_643", {})
    if trade.get("status") == "ok":
        rate = trade["parsed"]["rate"]
        if rate:
            points.append(_point("Trade-implied (pair 643)", 1.0 / rate,
                                 trade.get("source_timestamp"), fetched_dt, "lower"))

    cg = feeds.get("coingecko", {})
    if cg.get("status") == "ok":
        points.append(_point("CoinGecko", cg["parsed"], None, fetched_dt, "upper"))

    fs = feeds.get("freedomswap", {})
    if fs.get("status") == "ok":
        parsed = fs["parsed"]
        points.append(_point("FreedomSwap zanoPrice", parsed["zano_price"],
                             None, fetched_dt, "upper"))
        points.append(_point("FreedomSwap bestAsk", parsed["best_ask"],
                             None, fetched_dt, "lower"))
    return points


def compute_divergence(points):
    """Compute divergence over live (non-stale) points.

    Core divergence uses the core points (dashboard, headline,
    Trade-implied, CoinGecko, FreedomSwap zanoPrice and bestAsk);
    per-exchange points extend the full range only. Returns None when
    fewer than two live core points exist. The dict carries core
    min/max price and labels, core spread in percent, the full range
    in percent with its own extremes, and the per-cluster ranges.
    """
    live = [p for p in points if not p["stale"]]
    core = [p for p in live if not p["label"].startswith("exchange:")]
    if len(core) < 2:
        return None
    lo = min(core, key=lambda p: p["price"])
    hi = max(core, key=lambda p: p["price"])
    spread = (hi["price"] - lo["price"]) / lo["price"] * 100.0
    full_lo = min(live, key=lambda p: p["price"])
    full_hi = max(live, key=lambda p: p["price"])
    full_spread = ((full_hi["price"] - full_lo["price"]) / full_lo["price"] * 100.0)
    out = {
        "live_points": len(live),
        "core_points": len(core),
        "stale_points": len(points) - len(live),
        "min_price": lo["price"],
        "min_label": lo["label"],
        "max_price": hi["price"],
        "max_label": hi["label"],
        "spread_pct": spread,
        "full_range_pct": full_spread,
        "full_range_min_price": full_lo["price"],
        "full_range_min_label": full_lo["label"],
        "full_range_max_price": full_hi["price"],
        "full_range_max_label": full_hi["label"],
    }
    for cluster in ("upper", "lower"):
        members = [p for p in live if p["cluster"] == cluster]
        if len(members) >= 1:
            out["%s_min" % cluster] = min(p["price"] for p in members)
            out["%s_max" % cluster] = max(p["price"] for p in members)
            out["%s_count" % cluster] = len(members)
    return out


def coverage_table(raw, points):
    """Coverage sensitivity: reserves ZANO x each live price / circulating.

    Uses the dashboard reserves ZANO and circulating supply. Returns a
    list of rows {label, price, reserves_usd, coverage} for the
    dashboard, CoinGecko, Trade-implied, and headline points, or []
    when the dashboard feed is dead.
    """
    dash = raw["feeds"].get("dashboard", {})
    if dash.get("status") != "ok":
        return []
    parsed = dash["parsed"]
    reserves_zano = parsed.get("reserves_zano")
    circulating = parsed.get("circulating")
    if not reserves_zano or not circulating:
        return []
    wanted = {"dashboard", "CoinGecko", "Trade-implied (pair 643)", "ZanoStats headline"}
    rows = []
    for point in points:
        if point["label"] in wanted and not point["stale"]:
            reserves_usd = reserves_zano * point["price"]
            rows.append({
                "label": point["label"],
                "price": point["price"],
                "reserves_usd": reserves_usd,
                "coverage": reserves_usd / circulating,
            })
    return rows


def btcx_section(raw):
    """BTCX cross-checks (secondary, low weight: volume 0 on both sides).

    - Trade-implied BTCX USD = pair 745 rate (ZANO per BTCX) x the
      dashboard ZANO price.
    - ZanoStats BTCX USD = tradeStats BTCX price (in ZANO) x the
      headline ZANO price; when the headline is dead, the CoinGecko
      price is used instead, then the dashboard price, and the label
      records which price was used.
    - Gap ratio between the two BTCX USD figures.
    - Self-consistency: ZanoStats fUSD tradeStats price (in ZANO)
      against the live Trade pair 643 rate, in percent.
    """
    from zano_price_feed_monitor.fetch import trade_stat_price

    feeds = raw["feeds"]
    out = {"weight": "low: volume 0 on both sides"}
    trade745 = feeds.get("trade_745", {})
    dash = feeds.get("dashboard", {})
    head = feeds.get("headline", {})
    cg = feeds.get("coingecko", {})

    dashboard_price = None
    if dash.get("status") == "ok":
        dashboard_price = dash["parsed"]["zano_price_usd"]
    if trade745.get("status") == "ok" and dashboard_price:
        out["trade_rate_zano_per_btcx"] = trade745["parsed"]["rate"]
        out["trade_implied_btcx_usd"] = trade745["parsed"]["rate"] * dashboard_price
        out["trade_implied_basis"] = "pair 745 rate x dashboard ZANO price"

    headline_price = None
    headline_label = None
    if head.get("status") == "ok":
        headline_price = head["parsed"]["zano_usd"]
        headline_label = "ZanoStats headline"
    elif cg.get("status") == "ok":
        headline_price = cg["parsed"]
        headline_label = "CoinGecko (headline dead)"
    elif dashboard_price:
        headline_price = dashboard_price
        headline_label = "dashboard (headline and CoinGecko dead)"

    trade_stats = head["parsed"]["trade_stats"] if head.get("status") == "ok" else None
    btcx_zano = trade_stat_price(trade_stats, "BTCX")
    if btcx_zano is not None and headline_price:
        out["zanostats_btcx_price_zano"] = btcx_zano
        out["zanostats_btcx_usd"] = btcx_zano * headline_price
        out["zanostats_btcx_basis"] = "tradeStats BTCX price (ZANO) x %s" % headline_label
    if out.get("trade_implied_btcx_usd") and out.get("zanostats_btcx_usd"):
        out["gap_ratio"] = out["zanostats_btcx_usd"] / out["trade_implied_btcx_usd"]

    fusd_zano = trade_stat_price(trade_stats, "fUSD")
    trade643 = feeds.get("trade_643", {})
    if fusd_zano is not None and trade643.get("status") == "ok":
        rate = trade643["parsed"]["rate"]
        out["fusd_tradestats_zano"] = fusd_zano
        out["trade_643_rate"] = rate
        out["self_consistency_pct"] = (fusd_zano - rate) / rate * 100.0
    return out


def classify_rate(previous_rate, current_rate, current_updated_at, fetched_dt):
    """Distinguish a flat market from a stale feed for one pair.

    Returns "flat market" when the rate is unchanged and updatedAt is
    fresh, "stale feed" when updatedAt is old, "moved" when the rate
    changed, and "unknown" when the timestamp is missing.
    """
    if current_updated_at is None:
        return "unknown"
    if is_stale(current_updated_at, fetched_dt):
        return "stale feed"
    if previous_rate is not None and current_rate == previous_rate:
        return "flat market"
    return "moved"


def evaluate_alerts(record):
    """Evaluate alert rules for a built round record.

    Alert when core divergence is over 5%, or when any feed value is
    stale for more than 1 hour, or when the FreedomSwap emergency stop
    is on. STALE values never feed the divergence alert: they are
    excluded from the divergence math, and the stale alert is a
    separate message about the feed itself.
    """
    alerts = []
    div = record.get("divergence")
    if div is not None and div["spread_pct"] > ALERT_DIVERGENCE_PCT:
        alerts.append(("ALERT", "core divergence %.2f%% is over %.0f%% (%s $%.3f vs %s $%.3f)"
                       % (div["spread_pct"], ALERT_DIVERGENCE_PCT,
                          div["max_label"], div["max_price"],
                          div["min_label"], div["min_price"])))
    for point in record.get("points", []):
        if point["stale"]:
            alerts.append(("ALERT", "feed value STALE over 1 hour: %s (age %.0f s, source %s)"
                           % (point["label"], point["age_seconds"],
                              point["source_timestamp"])))
    fs = record["feeds"].get("freedomswap", {})
    if fs.get("status") == "ok" and fs["parsed"].get("emergency_stop"):
        alerts.append(("ALERT", "FreedomSwap emergency stop is ON"))
    return alerts
