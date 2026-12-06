"""Zano Price-Feed and Oracle Consistency Monitor.

Public API: collect_round, build_round, compute_divergence,
render_report. See README.md for usage.
"""

from zano_price_feed_monitor._version import __version__
from zano_price_feed_monitor.analysis import compute_divergence
from zano_price_feed_monitor.fetch import collect_round
from zano_price_feed_monitor.report import render_report
from zano_price_feed_monitor.snapshot import build_round

__all__ = [
    "__version__",
    "build_round",
    "collect_round",
    "compute_divergence",
    "render_report",
]
