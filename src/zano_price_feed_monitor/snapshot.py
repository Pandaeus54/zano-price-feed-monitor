"""Build one monitoring round from raw feeds, and print it.

A round record holds fetched_utc, every feed with its status, parsed
values, source timestamp and staleness, the divergence points, the
divergence result, the coverage sensitivity table, the BTCX section,
and the alerts. Change over time is computed from this monitor's own
history, never from the ZanoStats usd_24h_change field.
"""

import datetime

from zano_price_feed_monitor._version import __version__
from zano_price_feed_monitor.analysis import (
    btcx_section,
    build_points,
    classify_rate,
    compute_divergence,
    coverage_table,
    evaluate_alerts,
    parse_timestamp,
)

__all__ = ["build_round", "fmt_usd", "history_change", "print_round"]


def fmt_usd(value):
    """Format a number as dollars, for example $4,015,568.10."""
    return "$%s" % format(value, ",.2f")


def build_round(raw, previous_round=None):
    """Turn raw feeds from fetch.collect_round into a round record."""
    fetched_dt = parse_timestamp(raw["fetched_utc"])
    points = build_points(raw)
    divergence = compute_divergence(points)
    record = {
        "tool": "zano-price-feed-monitor",
        "tool_version": __version__,
        "fetched_utc": raw["fetched_utc"],
        "feeds": raw["feeds"],
        "points": points,
        "divergence": divergence,
        "coverage": coverage_table(raw, points),
        "btcx": btcx_section(raw),
        "alerts": [],
    }
    # Flat market vs stale feed, for the Trade pair 643 rate.
    trade = raw["feeds"].get("trade_643", {})
    prev_rate = None
    if previous_round is not None:
        prev_trade = previous_round.get("feeds", {}).get("trade_643", {})
        if prev_trade.get("status") == "ok":
            prev_rate = prev_trade["parsed"]["rate"]
    if trade.get("status") == "ok":
        record["trade_643_classification"] = classify_rate(
            prev_rate, trade["parsed"]["rate"],
            trade.get("source_timestamp"), fetched_dt)
    record["alerts"] = evaluate_alerts(record)
    return record


def history_change(rows):
    """ZANO price change from this monitor's own history.

    Returns (pct, since_timestamp) for the dashboard price between the
    first and the latest round, or None when fewer than two rounds
    exist. This replaces the untrusted ZanoStats usd_24h_change field.
    """
    if len(rows) < 2:
        return None
    first = rows[0]["feeds"].get("dashboard", {})
    latest = rows[-1]["feeds"].get("dashboard", {})
    if first.get("status") != "ok" or latest.get("status") != "ok":
        return None
    old = first["parsed"]["zano_price_usd"]
    new = latest["parsed"]["zano_price_usd"]
    if not old:
        return None
    return (new - old) / old * 100.0, rows[0]["fetched_utc"]


def print_round(record):
    """Print one round in human-readable form."""
    print("zano-price-feed-monitor %s - %s" % (record["tool_version"], record["fetched_utc"]))
    print("feed                         price        source timestamp        age    status")
    for point in record["points"]:
        age = ("%.0fs" % point["age_seconds"]) if point["source_timestamp"] else "-"
        status = "STALE" if point["stale"] else "live"
        print("%-28s $%-11.3f %-23s %-6s %s" % (
            point["label"], point["price"],
            point["source_timestamp"] or "none (fetch time only)",
            age, status))
    for name, feed in sorted(record["feeds"].items()):
        if feed.get("status") == "error":
            print("%-28s %-12s %-23s %-6s %s" % (
                name, "-", "-", "-", "DEAD: %s" % feed.get("error", "")))
    div = record.get("divergence")
    if div is not None:
        print("divergence (core): %.2f%% (%s $%.3f vs %s $%.3f, %d core points)"
              % (div["spread_pct"], div["max_label"], div["max_price"],
                 div["min_label"], div["min_price"], div["core_points"]))
        print("full range (incl. exchanges): %.2f%% (%s $%.3f vs %s $%.3f)"
              % (div["full_range_pct"], div["full_range_max_label"],
                 div["full_range_max_price"], div["full_range_min_label"],
                 div["full_range_min_price"]))
        if "upper_min" in div and "lower_min" in div:
            print("clusters: upper $%.3f-$%.3f (%d points), lower $%.3f-$%.3f (%d points)"
                  % (div["upper_min"], div["upper_max"], div["upper_count"],
                     div["lower_min"], div["lower_max"], div["lower_count"]))
    else:
        print("divergence: not computable (fewer than 2 live points)")
    if record.get("coverage"):
        print("coverage sensitivity (reserves ZANO x price / circulating):")
        for row in record["coverage"]:
            print("  %-28s $%-11.3f reserves %s  coverage %.4fx" % (
                row["label"], row["price"], fmt_usd(row["reserves_usd"]), row["coverage"]))
    btcx = record.get("btcx", {})
    if btcx.get("trade_implied_btcx_usd"):
        line = ("BTCX (low weight: volume 0 on both sides): Trade-implied %s"
                % fmt_usd(btcx["trade_implied_btcx_usd"]))
        if btcx.get("zanostats_btcx_usd"):
            line += "; ZanoStats %s" % fmt_usd(btcx["zanostats_btcx_usd"])
        if btcx.get("gap_ratio"):
            line += "; gap %.3fx" % btcx["gap_ratio"]
        print(line)
    if btcx.get("self_consistency_pct") is not None:
        print("ZanoStats self-consistency: fUSD tradeStats %.5f ZANO vs Trade 643 rate %.5f: %+.1f%%"
              % (btcx["fusd_tradestats_zano"], btcx["trade_643_rate"],
                 btcx["self_consistency_pct"]))
    if record.get("trade_643_classification"):
        print("Trade pair 643: %s" % record["trade_643_classification"])
    for level, msg in record["alerts"]:
        print("%s: %s" % (level, msg))
    if not record["alerts"]:
        print("OK: no alert threshold breached")
