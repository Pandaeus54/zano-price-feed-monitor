"""Command-line interface for the Zano Price-Feed Monitor.

Commands:
  check    poll every feed once, print prices, divergence, coverage,
           and BTCX, save the round to history
  history  show stored rounds
  report   render a static HTML report from stored rounds

Exit codes for check: 0 normal, 2 alert (divergence over 5% or a
feed stale over 1 hour), 1 fatal (every feed dead, or the round
could not be saved). history and report exit 1 when no rounds exist.
"""

import argparse
import os
import sys

from zano_price_feed_monitor import __version__
from zano_price_feed_monitor.fetch import collect_round
from zano_price_feed_monitor.report import write_report
from zano_price_feed_monitor.snapshot import build_round, history_change, print_round
from zano_price_feed_monitor.store import history_path, load_history, save_round

__all__ = ["main"]


def _data_dir(args):
    """Resolve the data directory: explicit flag, else ./data."""
    if args.data_dir is not None:
        return args.data_dir
    return os.path.join(os.getcwd(), "data")


def cmd_check(args):
    """Poll all feeds, print the round, and save it."""
    data_dir = _data_dir(args)
    previous = load_history(data_dir)
    try:
        raw = collect_round()
    except Exception as exc:  # noqa: BLE001 - collect_round catches per feed
        print("ERROR: round collection failed: %s" % exc, file=sys.stderr)
        return 1
    record = build_round(raw, previous[-1] if previous else None)
    print_round(record)
    try:
        save_round(data_dir, record)
    except OSError as exc:
        print("ERROR: could not save round: %s" % exc, file=sys.stderr)
        return 1
    print("round saved to %s" % history_path(data_dir))
    ok_feeds = sum(1 for f in record["feeds"].values() if f.get("status") == "ok")
    if ok_feeds == 0:
        print("FATAL: every feed is dead", file=sys.stderr)
        return 1
    if record["alerts"]:
        return 2
    return 0


def cmd_history(args):
    """Print stored rounds, newest last, plus the dashboard price change."""
    rows = load_history(_data_dir(args))
    if not rows:
        print("no rounds yet - run `check` first")
        return 0
    rows = rows[-args.limit:]
    print("%-20s %-12s %-10s %-10s %-9s %s" % (
        "fetched (UTC)", "divergence", "max", "min", "feeds OK", "alerts"))
    for row in rows:
        div = row.get("divergence")
        print("%-20s %-12s %-10s %-10s %-9s %s" % (
            row["fetched_utc"],
            ("%.2f%%" % div["spread_pct"]) if div else "-",
            ("$%.3f" % div["max_price"]) if div else "-",
            ("$%.3f" % div["min_price"]) if div else "-",
            "%d/%d" % (sum(1 for f in row["feeds"].values() if f.get("status") == "ok"),
                       len(row["feeds"])),
            len(row.get("alerts", []))))
    change = history_change(load_history(_data_dir(args)))
    if change is not None:
        pct, since = change
        print("dashboard ZANO price change since first round: %+.2f%% (since %s)" % (pct, since))
    return 0


def cmd_report(args):
    """Render the static HTML report from stored rounds."""
    data_dir = _data_dir(args)
    rows = load_history(data_dir)
    if not rows:
        print("no rounds yet - run `check` first")
        return 1
    out_path = args.out or os.path.join(data_dir, "report.html")
    write_report(rows, out_path)
    print("report written to %s" % out_path)
    return 0


def build_parser():
    """Build the argument parser."""
    parser = argparse.ArgumentParser(
        prog="zano-price-feed-monitor",
        description="Monitor consistency of public ZANO price feeds.")
    parser.add_argument("--version", action="version",
                        version="zano-price-feed-monitor " + __version__)
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("check", help="poll every feed once and save the round")
    p.add_argument("--data-dir", default=None)
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("history", help="show stored rounds")
    p.add_argument("--data-dir", default=None)
    p.add_argument("--limit", type=int, default=20)
    p.set_defaults(func=cmd_history)

    p = sub.add_parser("report", help="render a static HTML report")
    p.add_argument("--data-dir", default=None)
    p.add_argument("--out", default=None)
    p.set_defaults(func=cmd_report)
    return parser


def main(argv=None):
    """Entry point for the zano-price-feed-monitor console script."""
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
