"""Tests for the Zano Price-Feed Monitor. Stdlib unittest only.

No live network in tests: fetch is either mocked (urlopen) or replaced
with a fake request function fed by canned bodies. Fixtures come from
the spike raw snapshots where noted, or are hand-written small payloads.
"""

import http.client
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from zano_price_feed_monitor import __version__  # noqa: E402
from zano_price_feed_monitor.analysis import (  # noqa: E402
    build_points,
    classify_rate,
    compute_divergence,
    coverage_table,
    is_stale,
)
from zano_price_feed_monitor.fetch import (  # noqa: E402
    FetchError,
    collect_round,
    html_to_text,
    parse_coingecko,
    parse_dashboard,
    parse_dashboard_updated,
    parse_exchanges,
    parse_freedomswap,
    parse_headline,
    parse_orderbook,
    parse_trade_pair,
    parse_trade_pairs_page,
    request,
    trade_stat_price,
)
from zano_price_feed_monitor.report import render_report  # noqa: E402
from zano_price_feed_monitor.snapshot import build_round  # noqa: E402
from zano_price_feed_monitor.store import load_history, save_round  # noqa: E402

SPIKE_RAW = os.path.expanduser(
    "~/workspace/zano-quest/price-feed-monitor-spike/raw")
PROJECT_ROOT = os.path.join(os.path.dirname(__file__), "..")


def load_raw(*parts):
    with open(os.path.join(SPIKE_RAW, *parts), encoding="utf-8") as fh:
        return fh.read()


def make_fake(mapping):
    """Build a fake request_fn from {(url, data_json_or_None): (status, body, date)}."""
    def fake(url, data=None):
        key = (url, json.dumps(data, sort_keys=True) if data is not None else None)
        if key not in mapping:
            raise FetchError("unexpected request: %r" % (key,))
        status, body, http_date = mapping[key]
        if isinstance(body, Exception):
            raise body
        if isinstance(body, str):
            body = body.encode("utf-8")
        return status, body, http_date, 1
    return fake


def round1_mapping(headline_error=None, exchanges_body=None):
    """Fake mapping replaying the spike round 1 bodies."""
    from zano_price_feed_monitor.fetch import (
        COINGECKO_URL, DASHBOARD_URL, EXCHANGES_URL, FREEDOMSWAP_URL,
        HEADLINE_URL, TRADE_ORDERS_URL, TRADE_PAIR_URL)
    freedomswap = json.loads(load_raw("round1", "freedomswap.json"))
    mapping = {
        (DASHBOARD_URL, None): (200, load_raw("round1", "freedomdollar.html"), None),
        (HEADLINE_URL, "{}"): (200, load_raw("round1", "zanostats-price.json"),
                               "Sun, 06 Dec 2026 06:22:54 GMT"),
        (EXCHANGES_URL, None): (200, exchanges_body or load_raw("round1", "zanostats-exchanges.json"), None),
        (TRADE_PAIR_URL, '{"id": 643}'): (200, load_raw("round1", "trade-pair-643.json"), None),
        (TRADE_PAIR_URL, '{"id": 745}'): (200, load_raw("btcx-pair-745.json"), None),
        (TRADE_ORDERS_URL, '{"pairId": 643}'): (200, load_raw("fusd-orderbook-643.json"), None),
        (COINGECKO_URL, None): (200, load_raw("round1", "coingecko.json"), None),
        (FREEDOMSWAP_URL, None): (200, json.dumps({"payload": freedomswap}), None),
    }
    if headline_error is not None:
        mapping[(HEADLINE_URL, "{}")] = headline_error
    return mapping


class TestParsers(unittest.TestCase):
    def test_parse_dashboard_round1(self):
        parsed = parse_dashboard(html_to_text(load_raw("round1", "freedomdollar.html")))
        self.assertAlmostEqual(parsed["coverage_displayed"], 0.73, places=2)
        self.assertAlmostEqual(parsed["reserves_usd"], 4015568.10, places=2)
        self.assertAlmostEqual(parsed["reserves_zano"], 1584819.93, places=2)
        self.assertAlmostEqual(parsed["zano_price_usd"], 2.534, places=3)
        self.assertEqual(parsed["circulating"], 5500000)
        self.assertEqual(parsed["minted"], 12000000)
        self.assertEqual(parsed["dashboard_updated"], "12/6/2026, 6:21:41 AM")
        self.assertEqual(parse_dashboard_updated(parsed["dashboard_updated"]),
                         "2026-12-06T06:21:41Z")

    def test_parse_dashboard_missing_field_raises(self):
        with self.assertRaises(ValueError):
            parse_dashboard("nothing here at all")

    def test_parse_headline_round1(self):
        parsed = parse_headline(json.loads(load_raw("round1", "zanostats-price.json")))
        self.assertAlmostEqual(parsed["zano_usd"], 1.974, places=3)
        self.assertNotIn("usd_24h_change", json.dumps(parsed))
        self.assertAlmostEqual(trade_stat_price(parsed["trade_stats"], "fUSD"),
                               0.50607287449392712551, places=5)
        self.assertAlmostEqual(trade_stat_price(parsed["trade_stats"], "BTCX"),
                               22199.311740890688259, places=2)
        self.assertEqual(trade_stat_price(parsed["trade_stats"], "ZANO"), 1.0)

    def test_parse_exchanges_round1(self):
        parsed = parse_exchanges(json.loads(load_raw("round1", "zanostats-exchanges.json")))
        self.assertEqual(parsed["source"], "CoinGecko")
        self.assertEqual(parsed["fetched_at"], "2026-12-06T06:22:11Z")
        by_name = {e["exchange"]: e for e in parsed["exchanges"]}
        self.assertAlmostEqual(by_name["hotcoin"]["price_usd"], 2.70, places=2)
        self.assertAlmostEqual(by_name["xt"]["price_usd"], 2.45, places=2)
        self.assertAlmostEqual(by_name["biconomy"]["price_usd"], 2.49, places=2)
        self.assertEqual(by_name["hotcoin"]["updated_at"], "2026-12-06T06:21:00Z")

    def test_parse_trade_pair_643(self):
        parsed = parse_trade_pair(json.loads(load_raw("round1", "trade-pair-643.json")))
        self.assertEqual(parsed["first_code"], "fusd")
        self.assertEqual(parsed["second_code"], "zano")
        self.assertAlmostEqual(parsed["rate"], 0.413545759737, places=9)
        self.assertAlmostEqual(parsed["volume"], 0.1944492162283374, places=9)
        self.assertEqual(parsed["updated_at"], "2026-12-06T06:19:56Z")

    def test_parse_trade_pair_btcx_745(self):
        parsed = parse_trade_pair(json.loads(load_raw("btcx-pair-745.json")))
        self.assertEqual(parsed["first_code"], "btcx")
        self.assertEqual(parsed["second_code"], "zano")
        self.assertAlmostEqual(parsed["rate"], 6674.935104135225, places=4)

    def test_parse_orderbook_643(self):
        parsed = parse_orderbook(json.loads(load_raw("fusd-orderbook-643.json")))
        self.assertEqual(len(parsed["orders"]), 30)
        self.assertGreater(parsed["active"], 0)
        # Lowest active sell price across the book (not the 0.5 example
        # order quoted in the spike; cheaper sells sit below it).
        self.assertAlmostEqual(parsed["best_ask"], 0.2679, places=4)
        self.assertAlmostEqual(parsed["best_bid"], 0.5, places=2)

    def test_parse_trade_pairs_page(self):
        payload = {"success": True, "data": [
            {"id": 745, "first_currency": {"code": "btcx"},
             "second_currency": {"code": "zano"}, "rate": 6674.93,
             "updatedAt": "2026-12-06T06:19:56.725Z"},
            {"id": 643, "first_currency": {"code": "fusd"},
             "second_currency": {"code": "zano"}, "rate": 0.4135,
             "updatedAt": "2026-12-06T06:19:56.447Z"}]}
        pairs = parse_trade_pairs_page(payload)
        self.assertEqual(pairs[0]["id"], 745)
        self.assertEqual(pairs[0]["first_code"], "btcx")

    def test_parse_coingecko(self):
        self.assertAlmostEqual(
            parse_coingecko(json.loads(load_raw("round1", "coingecko.json"))), 2.53, places=2)

    def test_parse_freedomswap(self):
        payload = {"payload": json.loads(load_raw("round1", "freedomswap.json"))}
        parsed = parse_freedomswap(payload)
        self.assertAlmostEqual(parsed["zano_price"], 2.53, places=2)
        self.assertAlmostEqual(parsed["best_ask"], 1.977, places=3)
        self.assertAlmostEqual(parsed["best_bid"], 1.95, places=2)
        self.assertFalse(parsed["emergency_stop"])


class TestStaleness(unittest.TestCase):
    def test_round2_stale_exchanges_snapshot_flagged(self):
        """Spike round 2: exchanges snapshot 4 days old must be STALE."""
        raw = collect_round(make_fake(round1_mapping(
            exchanges_body=load_raw("round2", "zanostats-exchanges.json"))),
            fetched_utc="2026-12-06T06:54:11Z")
        record = build_round(raw)
        stale_labels = [p["label"] for p in record["points"] if p["stale"]]
        self.assertEqual(len(stale_labels), 4)  # ourbit, hotcoin, xt, biconomy
        self.assertTrue(all(l.startswith("exchange:") for l in stale_labels))
        # Stale points are excluded from divergence.
        live_labels = [p["label"] for p in record["points"] if not p["stale"]]
        self.assertNotIn("exchange:hotcoin", live_labels)
        self.assertTrue(any("STALE" in m for _, m in record["alerts"]))

    def test_round1_exchanges_fresh_not_stale(self):
        raw = collect_round(make_fake(round1_mapping()),
                            fetched_utc="2026-12-06T06:23:03Z")
        record = build_round(raw)
        self.assertEqual([p for p in record["points"] if p["stale"]], [])

    def test_is_stale_boundary(self):
        import datetime
        fetched = datetime.datetime(2026, 12, 6, 7, 0, 0, tzinfo=datetime.timezone.utc)
        self.assertFalse(is_stale("2026-12-06T06:00:00Z", fetched))
        self.assertTrue(is_stale("2026-12-06T05:59:59Z", fetched))


class TestPartialRead(unittest.TestCase):
    def test_incomplete_read_is_failure_not_data(self):
        """A truncated body must raise FetchError; nothing is returned to parse."""
        class FakeResp(object):
            status = 200
            headers = {}
            def __enter__(self):
                return self
            def __exit__(self, *exc):
                return False
            def read(self):
                raise http.client.IncompleteRead(b"x" * 8880)
        with mock.patch("urllib.request.urlopen", return_value=FakeResp()):
            with self.assertRaises(FetchError):
                request("https://example.invalid/x", tries=2, sleep_fn=lambda s: None)

    def test_partial_headline_body_never_parsed(self):
        """Even a partial body that contains the price field is discarded."""
        partial = load_raw("round1", "zanostats-price.json")[:8880]
        self.assertIn("zanoPrice", partial)  # the field IS in the partial body
        err = (None, FetchError("fetch failed after 6 tries: IncompleteRead"), None)
        raw = collect_round(make_fake(round1_mapping(headline_error=err)),
                            fetched_utc="2026-12-06T06:23:03Z")
        self.assertEqual(raw["feeds"]["headline"]["status"], "error")
        record = build_round(raw)
        labels = [p["label"] for p in record["points"]]
        self.assertNotIn("ZanoStats headline", labels)

    def test_retry_on_transient_then_success(self):
        import urllib.error
        class FakeResp(object):
            status = 200
            def __init__(self, body):
                self._body = body
                self.headers = {"Date": None}
            def __enter__(self):
                return self
            def __exit__(self, *exc):
                return False
            def read(self):
                return self._body
        calls = {"n": 0}
        def flaky(req, timeout=None):
            calls["n"] += 1
            if calls["n"] < 3:
                raise urllib.error.URLError("boom")
            return FakeResp(b'{"zano": {"usd": 2.53}}')
        with mock.patch("urllib.request.urlopen", side_effect=flaky):
            status, raw, _date, attempts = request(
                "https://example.invalid/x", tries=6, sleep_fn=lambda s: None)
        self.assertEqual(status, 200)
        self.assertEqual(attempts, 3)
        self.assertEqual(json.loads(raw)["zano"]["usd"], 2.53)

    def test_no_retry_on_400(self):
        import urllib.error
        def fail400(req, timeout=None):
            raise urllib.error.HTTPError(req.full_url, 400, "Bad Request", {}, None)
        with mock.patch("urllib.request.urlopen", side_effect=fail400):
            with self.assertRaises(FetchError) as ctx:
                request("https://example.invalid/x", tries=6, sleep_fn=lambda s: None)
        self.assertEqual(ctx.exception.status, 400)


class TestDivergence(unittest.TestCase):
    def test_spike_round1_numbers(self):
        raw = collect_round(make_fake(round1_mapping()),
                            fetched_utc="2026-12-06T06:23:03Z")
        record = build_round(raw)
        div = record["divergence"]
        self.assertIsNotNone(div)
        # Core: dashboard 2.534 vs headline 1.974 = 28.4%.
        self.assertAlmostEqual(div["spread_pct"], 28.37, places=1)
        self.assertEqual(div["max_label"], "dashboard")
        self.assertEqual(div["min_label"], "ZanoStats headline")
        # Full range: hotcoin 2.70 vs headline 1.974 = 36.8%.
        self.assertAlmostEqual(div["full_range_pct"], 36.8, places=1)
        self.assertEqual(div["full_range_max_label"], "exchange:hotcoin")
        self.assertEqual(div["upper_count"], 6)
        self.assertEqual(div["lower_count"], 3)

    def test_core_two_point_math(self):
        points = [
            {"label": "a", "price": 2.534, "stale": False, "cluster": "upper",
             "source_timestamp": None, "age_seconds": 0.0},
            {"label": "b", "price": 1.974, "stale": False, "cluster": "lower",
             "source_timestamp": None, "age_seconds": 0.0},
        ]
        div = compute_divergence(points)
        self.assertAlmostEqual(div["spread_pct"], 28.37, places=1)

    def test_graceful_degradation_headline_dead(self):
        """Headline dead: divergence still computed from Trade-implied + bestAsk."""
        raw = collect_round(make_fake(round1_mapping(
            headline_error=(None, FetchError("fetch failed after 6 tries"), None))),
            fetched_utc="2026-12-06T06:23:03Z")
        self.assertEqual(raw["feeds"]["headline"]["status"], "error")
        record = build_round(raw)
        div = record["divergence"]
        self.assertIsNotNone(div)
        lower = [p for p in record["points"]
                 if p["cluster"] == "lower" and not p["stale"]]
        self.assertEqual({p["label"] for p in lower},
                         {"Trade-implied (pair 643)", "FreedomSwap bestAsk"})
        self.assertEqual(div["min_label"], "FreedomSwap bestAsk")
        self.assertAlmostEqual(div["min_price"], 1.977, places=3)

    def test_coverage_table_round1(self):
        raw = collect_round(make_fake(round1_mapping()),
                            fetched_utc="2026-12-06T06:23:03Z")
        record = build_round(raw)
        rows = {r["label"]: r for r in record["coverage"]}
        self.assertAlmostEqual(rows["dashboard"]["coverage"], 0.7302, places=3)
        self.assertAlmostEqual(rows["CoinGecko"]["coverage"], 0.7290, places=3)
        self.assertAlmostEqual(rows["Trade-implied (pair 643)"]["coverage"], 0.6968, places=3)
        self.assertAlmostEqual(rows["ZanoStats headline"]["coverage"], 0.5688, places=3)

    def test_btcx_section_round1(self):
        raw = collect_round(make_fake(round1_mapping()),
                            fetched_utc="2026-12-06T06:23:03Z")
        record = build_round(raw)
        btcx = record["btcx"]
        self.assertAlmostEqual(btcx["trade_implied_btcx_usd"], 16914.27, places=0)
        self.assertAlmostEqual(btcx["zanostats_btcx_usd"], 43821.44, places=0)
        self.assertAlmostEqual(btcx["gap_ratio"], 2.59, places=2)
        # Self-consistency: fUSD tradeStats 0.50607 vs Trade 643 rate 0.41355 = +22.4%.
        self.assertAlmostEqual(btcx["self_consistency_pct"], 22.4, places=1)

    def test_usd_24h_change_never_used(self):
        """A wild usd_24h_change value must not change any output."""
        payload = json.loads(load_raw("round1", "zanostats-price.json"))
        payload["data"]["zanoPrice"]["usd_24h_change"] = -99.9
        wild = parse_headline(payload)
        payload2 = json.loads(load_raw("round1", "zanostats-price.json"))
        normal = parse_headline(payload2)
        self.assertEqual(wild, normal)
        # A full round built with the wild value gives identical points
        # and divergence to the normal round.
        mapping = round1_mapping()
        wild_headline = json.loads(load_raw("round1", "zanostats-price.json"))
        wild_headline["data"]["zanoPrice"]["usd_24h_change"] = -99.9
        from zano_price_feed_monitor.fetch import HEADLINE_URL
        mapping[(HEADLINE_URL, "{}")] = (
            200, json.dumps(wild_headline), "Sun, 06 Dec 2026 06:22:54 GMT")
        wild_record = build_round(
            collect_round(make_fake(mapping), fetched_utc="2026-12-06T06:23:03Z"))
        normal_record = build_round(
            collect_round(make_fake(round1_mapping()), fetched_utc="2026-12-06T06:23:03Z"))
        self.assertEqual(wild_record["points"], normal_record["points"])
        self.assertEqual(wild_record["divergence"], normal_record["divergence"])
        self.assertNotIn("usd_24h_change", json.dumps(wild_record))
        self.assertNotIn("24h_change", json.dumps(wild_record))

    def test_flat_market_vs_stale_feed(self):
        import datetime
        fetched = datetime.datetime(2026, 12, 6, 6, 54, tzinfo=datetime.timezone.utc)
        self.assertEqual(classify_rate(0.413545759737, 0.413545759737,
                                       "2026-12-06T06:50:12Z", fetched), "flat market")
        self.assertEqual(classify_rate(0.413545759737, 0.413545759737,
                                       "2026-12-02T15:15:50Z", fetched), "stale feed")
        self.assertEqual(classify_rate(0.413545759737, 0.42,
                                       "2026-12-06T06:50:12Z", fetched), "moved")
        self.assertEqual(classify_rate(None, 0.42, None, fetched), "unknown")


class TestCliAndStore(unittest.TestCase):
    def _fake_round(self, price=2.53, headline=1.97):
        from zano_price_feed_monitor.fetch import (
            COINGECKO_URL, DASHBOARD_URL, EXCHANGES_URL, FREEDOMSWAP_URL,
            HEADLINE_URL, TRADE_ORDERS_URL, TRADE_PAIR_URL)
        html = load_raw("round1", "freedomdollar.html")
        head = json.loads(load_raw("round1", "zanostats-price.json"))
        head["data"]["zanoPrice"]["usd"] = headline
        exch = {"data": {"hotcoin": {"priceUsd": price, "spreadPercentage": 1.0,
                                     "updatedAt": "2026-12-06T06:21:00+00:00",
                                     "volumeUsd24h": 1000}},
                "fetchedAt": "2026-12-06T06:22:11.228Z", "source": "CoinGecko"}
        mapping = {
            (DASHBOARD_URL, None): (200, html, None),
            (HEADLINE_URL, "{}"): (200, json.dumps(head), "Sun, 06 Dec 2026 06:22:54 GMT"),
            (EXCHANGES_URL, None): (200, json.dumps(exch), None),
            (TRADE_PAIR_URL, '{"id": 643}'): (200, load_raw("round1", "trade-pair-643.json"), None),
            (TRADE_PAIR_URL, '{"id": 745}'): (200, load_raw("btcx-pair-745.json"), None),
            (TRADE_ORDERS_URL, '{"pairId": 643}'): (200, load_raw("fusd-orderbook-643.json"), None),
            (COINGECKO_URL, None): (200, json.dumps({"zano": {"usd": price}}), None),
            (FREEDOMSWAP_URL, None): (200, json.dumps({"payload": {
                "zanoPrice": price, "buy": 1.002, "sell": 0.998,
                "zanoBestAsk": headline, "zanoBestBid": 1.95,
                "emergencyStop": False}}), None),
        }
        return collect_round(make_fake(mapping), fetched_utc="2026-12-06T06:23:03Z")

    def test_check_exit_2_on_alert(self):
        from zano_price_feed_monitor import cli
        with tempfile.TemporaryDirectory() as tmp:
            raw = self._fake_round(price=2.53, headline=1.97)
            with mock.patch.object(cli, "collect_round", return_value=raw):
                self.assertEqual(cli.main(["check", "--data-dir", tmp]), 2)
            self.assertEqual(len(load_history(tmp)), 1)

    def test_check_exit_0_when_no_alert(self):
        from zano_price_feed_monitor import cli
        with tempfile.TemporaryDirectory() as tmp:
            raw = self._fake_round(price=2.53, headline=2.52)
            with mock.patch.object(cli, "collect_round", return_value=raw):
                self.assertEqual(cli.main(["check", "--data-dir", tmp]), 0)

    def test_check_exit_1_when_all_feeds_dead(self):
        from zano_price_feed_monitor import cli
        raw = {"fetched_utc": "2026-12-06T06:23:03Z",
               "feeds": {name: {"status": "error", "error": "boom", "http_status": None,
                                "attempts": 6}
                         for name in ("dashboard", "headline", "exchanges", "trade_643",
                                      "trade_745", "orderbook_643", "coingecko", "freedomswap")}}
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(cli, "collect_round", return_value=raw):
                self.assertEqual(cli.main(["check", "--data-dir", tmp]), 1)

    def test_history_append_load_and_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            first = build_round(self._fake_round(price=2.53, headline=1.97))
            second = build_round(self._fake_round(price=2.52, headline=1.96))
            save_round(tmp, first)
            save_round(tmp, second)
            rows = load_history(tmp)
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0]["fetched_utc"], "2026-12-06T06:23:03Z")
            html = render_report(rows)
            self.assertIn("28.63", html)
            self.assertIn("core divergence", html)
            self.assertIn("<svg", html)
            # The report names the field only to say it is never used;
            # its VALUE (-14.17 in the spike payload) must not appear.
            self.assertNotIn("-14.17", html)

    def test_version(self):
        self.assertEqual(__version__, "0.1.0")


class TestDocsNoDashes(unittest.TestCase):
    def test_no_em_dash_or_en_dash_in_docs(self):
        for name in ("README.md", "VERIFIKASI.md", "CHANGELOG.md"):
            path = os.path.join(PROJECT_ROOT, name)
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
            self.assertNotIn("\u2014", text, name)
            self.assertNotIn("\u2013", text, name)


if __name__ == "__main__":
    unittest.main()
