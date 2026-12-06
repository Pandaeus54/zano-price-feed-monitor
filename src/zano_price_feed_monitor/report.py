"""Static HTML report rendering (no server, no JavaScript needed)."""

import html

from zano_price_feed_monitor._version import __version__
from zano_price_feed_monitor.fetch import utcnow_iso
from zano_price_feed_monitor.snapshot import fmt_usd, history_change

__all__ = ["render_report", "svg_chart", "write_report"]


def svg_chart(rows, width=720, height=220):
    """Inline SVG line chart of core divergence over time."""
    pts = [(r["fetched_utc"], r["divergence"]["spread_pct"])
           for r in rows if r.get("divergence") is not None]
    if len(pts) < 2:
        return "<p>Not enough rounds yet for a chart (need at least 2 rounds with divergence).</p>"
    values = [v for _, v in pts]
    lo = min(min(values), 5.0) - 1.0
    hi = max(max(values), 5.0) + 1.0
    span = hi - lo or 1.0
    step_x = width / max(len(pts) - 1, 1)
    coords = []
    for i, (_, v) in enumerate(pts):
        x = 40 + i * step_x * 0.85
        y = 10 + (hi - v) / span * (height - 40)
        coords.append((x, y))
    poly = " ".join("%.1f,%.1f" % (x, y) for x, y in coords)
    y5 = 10 + (hi - 5.0) / span * (height - 40)
    circles = "".join(
        '<circle cx="%.1f" cy="%.1f" r="3" fill="#b3541e"/>' % (x, y) for x, y in coords)
    labels = "".join(
        '<text x="%.1f" y="%.1f" font-size="10" fill="#555">%.1f%%</text>' % (x, y - 8, v)
        for (x, y), (_, v) in zip(coords, pts))
    first = pts[0][0][:10]
    last = pts[-1][0][:10]
    return (
        '<svg width="%d" height="%d" viewBox="0 0 %d %d" xmlns="http://www.w3.org/2000/svg">'
        '<line x1="40" y1="%.1f" x2="%d" y2="%.1f" stroke="#888" stroke-dasharray="4 3"/>'
        '<text x="42" y="%.1f" font-size="10" fill="#888">alert level 5%%</text>'
        '<polyline points="%s" fill="none" stroke="#b3541e" stroke-width="2"/>%s%s'
        '<text x="40" y="%d" font-size="10" fill="#555">%s</text>'
        '<text x="%d" y="%d" font-size="10" fill="#555" text-anchor="end">%s</text>'
        '</svg>'
        % (width + 40, height, width + 40, height, y5, width + 30, y5, y5 - 4,
           poly, circles, labels, height - 4, first, width + 30, height - 4, last)
    )


def render_report(rows):
    """Render the full HTML report document for stored rounds."""
    latest = rows[-1]
    esc = html.escape
    div = latest.get("divergence")
    if div is not None:
        div_html = ("<p><span class=\"big\">%.2f%%</span> core divergence "
                    "(%s $%.3f vs %s $%.3f, %d live points)</p>"
                    % (div["spread_pct"], esc(div["max_label"]), div["max_price"],
                       esc(div["min_label"]), div["min_price"], div["live_points"]))
    else:
        div_html = "<p>Core divergence not computable in the latest round.</p>"
    alert_html = ""
    for level, msg in latest.get("alerts", []):
        alert_html += '<p class="alert %s">%s: %s</p>' % (level.lower(), esc(level), esc(msg))
    if not alert_html:
        alert_html = '<p class="alert ok">OK: no alert threshold breached.</p>'

    feed_rows = ""
    for point in latest.get("points", []):
        feed_rows += (
            "<tr><td>%s</td><td>$%.3f</td><td>%s</td><td>%s</td><td>%s</td></tr>"
            % (esc(point["label"]), point["price"],
               esc(point["source_timestamp"] or "none (fetch time only)"),
               ("%.0f s" % point["age_seconds"]) if point["source_timestamp"] else "-",
               "STALE" if point["stale"] else "live"))
    for name in sorted(latest["feeds"]):
        feed = latest["feeds"][name]
        if feed.get("status") == "error":
            feed_rows += (
                "<tr><td>%s</td><td>-</td><td>-</td><td>-</td><td>DEAD: %s</td></tr>"
                % (esc(name), esc(feed.get("error", ""))))

    history_rows = ""
    for row in reversed(rows):
        d = row.get("divergence")
        history_rows += (
            "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%d/%d</td><td>%s</td></tr>"
            % (esc(row["fetched_utc"]),
               ("%.2f%%" % d["spread_pct"]) if d else "-",
               ("$%.3f" % d["max_price"]) if d else "-",
               ("$%.3f" % d["min_price"]) if d else "-",
               sum(1 for f in row["feeds"].values() if f.get("status") == "ok"),
               len(row["feeds"]),
               esc("; ".join(m for _, m in row.get("alerts", [])) or "none")))
    change = history_change(rows)
    change_html = ""
    if change is not None:
        pct, since = change
        change_html = ("<p>Dashboard ZANO price change since first round: %+.2f%% "
                       "(since %s, computed from this monitor's own history).</p>"
                       % (pct, esc(since)))
    return """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Zano Price-Feed Monitor - report</title>
<style>
body { font-family: system-ui, sans-serif; max-width: 860px; margin: 2em auto; padding: 0 1em; color: #222; }
h1 { font-size: 1.6em; } h2 { font-size: 1.2em; margin-top: 1.5em; }
table { border-collapse: collapse; width: 100%%; font-size: 0.9em; }
th, td { border: 1px solid #ccc; padding: 4px 8px; text-align: right; }
th:first-child, td:first-child { text-align: left; }
.alert { padding: 0.5em 0.8em; border-left: 4px solid #888; background: #f5f5f5; }
.alert.alert { border-color: #b3261e; background: #fdecea; }
.alert.ok { border-color: #2e7d32; background: #e8f5e9; }
.big { font-size: 2em; font-weight: bold; }
.muted { color: #555; font-size: 0.9em; }
</style>
</head>
<body>
<h1>Zano Price-Feed and Oracle Consistency Monitor %s</h1>
<p class="muted">Community monitoring tool. Not affiliated with Zano, ZanoStats,
Freedom Dollar, Trade, CoinGecko, or FreedomSwap. Data sources are public
feeds, no API key, no wallet, no sign-in. Report generated %s from %d round(s).</p>
<h2>Latest round (%s)</h2>
%s
%s
<h2>Core divergence trend</h2>
%s
<h2>Latest feed values</h2>
<table>
<tr><th>Feed</th><th>Price</th><th>Source timestamp</th><th>Age</th><th>Status</th></tr>
%s
</table>
<h2>History</h2>
<table>
<tr><th>Fetched (UTC)</th><th>Divergence</th><th>Max</th><th>Min</th>
<th>Feeds OK</th><th>Alerts</th></tr>
%s
</table>
%s
<h2>How divergence is computed</h2>
<p>Core divergence = (max - min) / min over live, non-stale core ZANO/USD points:
dashboard price, ZanoStats headline, Trade-implied (1 / pair 643 rate,
assuming fUSD = $1), CoinGecko, and FreedomSwap zanoPrice and bestAsk as
separate points. Per-exchange points extend the full range, not the core.
STALE points are excluded and never trigger an alert. Alert when core
divergence is over 5%% or a feed value is stale over 1 hour. Price change
over time is computed from this monitor's own history, never from the
ZanoStats usd_24h_change field.</p>
<p class="muted">Nothing here is financial advice. Dashboard "Last updated" is
read as UTC; the page states no time zone. See README.md and VERIFIKASI.md.</p>
</body>
</html>
""" % (
        esc(__version__),
        esc(utcnow_iso()),
        len(rows),
        esc(latest["fetched_utc"]),
        div_html,
        alert_html,
        svg_chart(rows),
        feed_rows,
        history_rows,
        change_html,
    )


def write_report(rows, out_path):
    """Write the rendered report to a file. Returns the path."""
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(render_report(rows))
    return out_path
