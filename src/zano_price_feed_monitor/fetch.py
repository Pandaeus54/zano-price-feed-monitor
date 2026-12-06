"""Transport and parsers for the public ZANO price feeds.

Transport rules (binding, from the spike report):
- Stdlib urllib only, through the VM proxy env that already exists.
  No wallet, no API key, no sign-in. Read-only.
- Timeout 60 seconds per attempt. Retry each feed up to 6 times with
  a backoff of 1.5 seconds, growing per attempt.
- A partial read (http.client.IncompleteRead, truncated body) is a
  FAILURE, never data. The partial body is discarded and never parsed,
  even when the field being sought sits before the cut point.
- HTTPError is recorded with its status plus the first 200 characters
  of the body. Only 429 and 5xx are retried; 400/404 fail at once.
- User-Agent carries the tool name and version only, no repo URL,
  because no repo exists yet.

Parsers fail loudly with the missing field names instead of returning
stale numbers. The ZanoStats `usd_24h_change` field is never read:
no parser in this module touches it, and no output carries it.
"""

import datetime
import email.utils
import html
import http.client
import json
import re
import time
import urllib.error
import urllib.request

__all__ = [
    "DASHBOARD_URL",
    "USER_AGENT",
    "FetchError",
    "collect_round",
    "html_to_text",
    "parse_coingecko",
    "parse_dashboard",
    "parse_dashboard_updated",
    "parse_exchanges",
    "parse_freedomswap",
    "parse_headline",
    "parse_http_date",
    "parse_iso",
    "parse_orderbook",
    "parse_trade_pair",
    "parse_trade_pairs_page",
    "request",
    "trade_stat_price",
    "utcnow_iso",
]

USER_AGENT = "zano-price-feed-monitor/0.1.0 (community monitoring tool)"
MAX_TRIES = 6
TIMEOUT = 60
BACKOFF_BASE = 1.5

DASHBOARD_URL = "https://www.freedomdollar.com/"
HEADLINE_URL = "https://api.zanostats.com/api/get-zano-price"
EXCHANGES_URL = "https://zanostats.com/api/exchange-market-data"
TRADE_PAIR_URL = "https://api.trade.zano.org/api/dex/get-pair"
TRADE_PAIRS_PAGE_URL = "https://api.trade.zano.org/api/dex/get-pairs-page"
TRADE_ORDERS_URL = "https://api.trade.zano.org/api/orders/get-page"
COINGECKO_URL = "https://api.coingecko.com/api/v3/simple/price?ids=zano&vs_currencies=usd"
FREEDOMSWAP_URL = "https://freedomswap.com/api/rates"

TRADE_FUSD_PAIR_ID = 643
TRADE_BTCX_PAIR_ID = 745


class FetchError(Exception):
    """A feed fetch failed after all retries (or at once, if fatal)."""

    def __init__(self, message, status=None, attempts=0):
        super(FetchError, self).__init__(message)
        self.status = status
        self.attempts = attempts


def utcnow_iso():
    """Current UTC time as an ISO-8601 string with a Z suffix."""
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_iso_to_dt(value):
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


def parse_iso(value):
    """Parse an ISO-8601 timestamp to an ISO string in UTC, or None."""
    dt = _parse_iso_to_dt(value)
    if dt is None:
        return None
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_http_date(value):
    """Parse an HTTP Date header to an ISO string in UTC, or None."""
    if not value:
        return None
    try:
        dt = email.utils.parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    return dt.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def request(url, data=None, timeout=TIMEOUT, tries=MAX_TRIES, sleep_fn=time.sleep):
    """Fetch one URL with retries. Returns (status, body_bytes, http_date, attempts).

    Raises:
        FetchError: If every attempt fails, or on a non-retryable HTTP
            status. A partial read raises FetchError too; the partial
            body is never returned, so no caller can parse it.
    """
    body = json.dumps(data).encode("utf-8") if data is not None else None
    if body is not None:
        headers = {"User-Agent": USER_AGENT, "Content-Type": "application/json",
                   "Accept": "application/json"}
    else:
        headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    last_err = ""
    for attempt in range(1, tries + 1):
        req = urllib.request.Request(url, data=body, headers=headers,
                                     method="POST" if body is not None else "GET")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                return resp.status, raw, resp.headers.get("Date"), attempt
        except http.client.IncompleteRead as exc:
            last_err = "IncompleteRead: %d bytes received, body truncated" % len(exc.partial)
        except urllib.error.HTTPError as exc:
            try:
                detail = exc.read().decode("utf-8", "replace")[:200]
            except Exception:
                detail = ""
            message = "HTTPError %s: %s" % (exc.code, detail)
            if exc.code == 429 or exc.code >= 500:
                last_err = message
            else:
                raise FetchError(message, status=exc.code, attempts=attempt)
        except Exception as exc:  # noqa: BLE001 - record and retry
            last_err = "%s: %s" % (type(exc).__name__, exc)
        if attempt < tries:
            sleep_fn(BACKOFF_BASE * attempt)
    raise FetchError("fetch failed after %d tries: %s" % (tries, last_err), attempts=tries)


def _request_json(request_fn, url, data=None):
    """Fetch and JSON-decode one endpoint. Returns (payload, status, http_date, attempts)."""
    status, raw, http_date, attempts = request_fn(url, data)
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise FetchError("invalid JSON from %s: %s" % (url, exc), status=status, attempts=attempts)
    return payload, status, http_date, attempts


def _request_text(request_fn, url):
    """Fetch one page as text. Returns (text, status, http_date, attempts)."""
    status, raw, http_date, attempts = request_fn(url)
    return raw.decode("utf-8", "replace"), status, http_date, attempts


# ---------------------------------------------------------------------------
# Dashboard (freedomdollar.com, server-rendered HTML)
# ---------------------------------------------------------------------------

def html_to_text(page):
    """Strip HTML to plain text, keeping labelled numbers next to labels."""
    page = re.sub(r"(?i)<(br|/p|/div|/li|/tr|/h\d)[^>]*>", "\n", page)
    page = re.sub(r"(?i)<script[^>]*>.*?</script>", " ", page, flags=re.S)
    page = re.sub(r"(?i)<style[^>]*>.*?</style>", " ", page, flags=re.S)
    page = re.sub(r"<[^>]+>", " ", page)
    page = html.unescape(page)
    page = re.sub(r"[ \t]+", " ", page)
    page = re.sub(r"\n\s*\n+", "\n", page)
    return page


def parse_amount(text):
    """Parse '5,500,000' or '5.9M' into a float."""
    text = text.strip().replace(",", "")
    if text.endswith(("M", "m")):
        return float(text[:-1]) * 1000000
    if text.endswith(("K", "k")):
        return float(text[:-1]) * 1000
    return float(text)


def parse_dashboard(text):
    """Extract dashboard fields from the page text.

    Returns a dict with coverage_displayed, reserves_usd, reserves_zano,
    zano_price_usd, and whichever of circulating, minted, and
    dashboard_updated could be found.

    Raises:
        ValueError: If any required field is missing from the page.
    """
    flat = re.sub(r"\s+", " ", text)
    out = {}

    m = re.search(r"COVERAGE RATIO\s*([0-9]+(?:\.[0-9]+)?)\s*x", flat, re.I)
    if m:
        out["coverage_displayed"] = float(m.group(1))

    m = re.search(
        r"Last updated:\s*([0-9]{1,2}/[0-9]{1,2}/[0-9]{4},"
        r"\s*[0-9]{1,2}:[0-9]{2}:[0-9]{2}\s*[AP]M)",
        flat, re.I)
    if m:
        out["dashboard_updated"] = m.group(1)

    # Public reserves: "$4,015,568.10 $2.534 x 1,584,819.93 ZANO"
    m = re.search(
        r"\$\s*([0-9][0-9,]*\.[0-9]{2})\s*\$\s*([0-9]+(?:\.[0-9]+)?)"
        r"\s*[xX\xd7]\s*([0-9][0-9,]*\.[0-9]{2})\s*ZANO",
        flat)
    if m:
        out["reserves_usd"] = float(m.group(1).replace(",", ""))
        out["zano_price_usd"] = float(m.group(2))
        out["reserves_zano"] = float(m.group(3).replace(",", ""))

    m = re.search(r"CIRCULATING TOKENS[.,]?\s*([0-9][0-9,]*\.?[0-9]*\s*[MK]?)", flat, re.I)
    if not m:
        m = re.search(r"ISSUED fUSD Tokens\s*([0-9][0-9,]*\.?[0-9]*\s*[MK]?)\s*fUSD", flat, re.I)
    if m:
        out["circulating"] = parse_amount(m.group(1))

    m = re.search(r"MINTED TOKENS[.,]?\s*([0-9][0-9,]*\.?[0-9]*\s*[MK]?)", flat, re.I)
    if m:
        out["minted"] = parse_amount(m.group(1))

    missing = [k for k in ("coverage_displayed", "reserves_usd", "reserves_zano",
                           "zano_price_usd") if k not in out]
    if missing:
        raise ValueError("dashboard fields missing from page: " + ", ".join(missing))
    return out


def parse_dashboard_updated(value):
    """Parse a dashboard 'Last updated' stamp to an ISO string in UTC.

    ASSUMPTION (documented in README and VERIFIKASI): the page states
    no time zone, so the stamp is read as UTC. Supporting evidence from
    the spike: the round 1 stamp (12/6/2026, 6:21:41 AM) was about one
    minute before the fetch, which only holds if the stamp is UTC.
    """
    if not value:
        return None
    try:
        dt = datetime.datetime.strptime(value.strip(), "%m/%d/%Y, %I:%M:%S %p")
    except ValueError:
        return None
    return dt.replace(tzinfo=datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------------------
# ZanoStats headline (POST get-zano-price, body {})
# ---------------------------------------------------------------------------

def parse_headline(payload):
    """Parse the ZanoStats headline bundle.

    Returns {"zano_usd": float, "trade_stats": raw tradeStats dict}.
    The `usd_24h_change` field is deliberately never read: it moved
    -17.86% to -14.09% to -14.17% in about 15 minutes in the spike
    while the price barely moved, so it cannot be trusted. Change over
    time is computed from this monitor's own history instead.
    """
    try:
        data = payload["data"]
        zano_price = data["zanoPrice"]
        usd = float(zano_price["usd"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("headline payload missing data.zanoPrice.usd: %s" % exc)
    return {"zano_usd": usd, "trade_stats": data.get("tradeStats")}


def trade_stat_price(trade_stats, ticker):
    """Price (in ZANO units) of one asset from tradeStats, or None.

    tradeStats prices are in ZANO, not USD: ZANO itself is "1", and
    fUSD is about "0.506", which times the headline ZANO price lands
    on the $1 peg. USD price = price in ZANO x headline ZANO price.
    """
    if not isinstance(trade_stats, dict):
        return None
    assets = trade_stats.get("assets")
    if not isinstance(assets, list):
        return None
    for asset in assets:
        if isinstance(asset, dict) and asset.get("ticker") == ticker:
            try:
                return float(asset["price"])
            except (KeyError, TypeError, ValueError):
                return None
    return None


# ---------------------------------------------------------------------------
# ZanoStats exchanges (GET exchange-market-data, source CoinGecko)
# ---------------------------------------------------------------------------

def parse_exchanges(payload):
    """Parse the per-exchange market data payload.

    Returns {"exchanges": [...], "fetched_at": ISO or None, "source": str}.
    Each exchange entry carries price_usd, spread_percentage,
    volume_usd_24h, and updated_at (ISO in UTC, or None).
    """
    try:
        data = payload["data"]
        fetched_at = parse_iso(payload.get("fetchedAt"))
        source = payload.get("source")
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError("exchanges payload missing data: %s" % exc)
    if not isinstance(data, dict) or not data:
        raise ValueError("exchanges payload has no exchange entries")
    exchanges = []
    for name, entry in data.items():
        try:
            exchanges.append({
                "exchange": name,
                "price_usd": float(entry["priceUsd"]),
                "spread_percentage": entry.get("spreadPercentage"),
                "volume_usd_24h": entry.get("volumeUsd24h"),
                "updated_at": parse_iso(entry.get("updatedAt")),
            })
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("exchange %s missing priceUsd: %s" % (name, exc))
    return {"exchanges": exchanges, "fetched_at": fetched_at, "source": source}


# ---------------------------------------------------------------------------
# Trade DEX (api.trade.zano.org)
# ---------------------------------------------------------------------------

def parse_trade_pair(payload):
    """Parse one get-pair response (pair 643 fUSD/ZANO or 745 BTCX/ZANO)."""
    try:
        data = payload["data"]
        pair = {
            "id": data["id"],
            "first_code": data["first_currency"]["code"],
            "second_code": data["second_currency"]["code"],
            "rate": float(data["rate"]),
            "high": float(data["high"]),
            "low": float(data["low"]),
            "volume": float(data["volume"]),
            "updated_at": parse_iso(data.get("updatedAt")),
            "created_at": parse_iso(data.get("createdAt")),
        }
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("trade pair payload missing fields: %s" % exc)
    if pair["rate"] == 0:
        raise ValueError("trade pair rate is 0 (dead pair)")
    return pair


def parse_trade_pairs_page(payload):
    """Parse a get-pairs-page response into a list of pair dicts.

    The page is 1-based; page 0 is rejected with 400 by the API.
    Each entry carries id, first/second currency codes, rate, and
    updated_at. The shape is read defensively: data may be a list or
    a dict holding a list under "pairs".
    """
    try:
        data = payload["data"]
    except (KeyError, TypeError) as exc:
        raise ValueError("pairs page payload missing data: %s" % exc)
    if isinstance(data, dict):
        items = data.get("pairs") or data.get("items") or []
    elif isinstance(data, list):
        items = data
    else:
        raise ValueError("pairs page data has unexpected shape")
    pairs = []
    for item in items:
        try:
            pairs.append({
                "id": item["id"],
                "first_code": item["first_currency"]["code"],
                "second_code": item["second_currency"]["code"],
                "rate": float(item["rate"]),
                "updated_at": parse_iso(item.get("updatedAt")),
            })
        except (KeyError, TypeError, ValueError):
            continue
    return pairs


def parse_orderbook(payload):
    """Parse an orders/get-page response.

    Returns {"orders": [...], "active": int, "best_ask": float or None,
    "best_bid": float or None}. Best ask is the lowest active sell
    price, best bid the highest active buy price. Each order carries
    type, price, amount, status, created_at, and updated_at.
    """
    try:
        items = payload["data"]
    except (KeyError, TypeError) as exc:
        raise ValueError("order book payload missing data: %s" % exc)
    if not isinstance(items, list):
        raise ValueError("order book data is not a list")
    orders = []
    for item in items:
        try:
            orders.append({
                "id": item.get("id"),
                "type": item.get("type"),
                "price": float(item["price"]),
                "amount": float(item["amount"]),
                "status": item.get("status"),
                "created_at": parse_iso(item.get("createdAt")),
                "updated_at": parse_iso(item.get("updatedAt")),
            })
        except (KeyError, TypeError, ValueError):
            continue
    active = [o for o in orders if o["status"] == "active"]
    sells = [o["price"] for o in active if o["type"] == "sell"]
    buys = [o["price"] for o in active if o["type"] == "buy"]
    return {
        "orders": orders,
        "active": len(active),
        "best_ask": min(sells) if sells else None,
        "best_bid": max(buys) if buys else None,
    }


# ---------------------------------------------------------------------------
# CoinGecko and FreedomSwap
# ---------------------------------------------------------------------------

def parse_coingecko(payload):
    """Parse the CoinGecko simple/price payload. No timestamp is returned."""
    try:
        return float(payload["zano"]["usd"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("coingecko payload missing zano.usd: %s" % exc)


def parse_freedomswap(payload):
    """Parse the FreedomSwap rates payload (under the "payload" key)."""
    try:
        data = payload["payload"]
        out = {
            "zano_price": float(data["zanoPrice"]),
            "buy": float(data["buy"]),
            "sell": float(data["sell"]),
            "best_ask": float(data["zanoBestAsk"]),
            "best_bid": float(data["zanoBestBid"]),
            "emergency_stop": bool(data["emergencyStop"]),
        }
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("freedomswap payload missing rates fields: %s" % exc)
    return out


# ---------------------------------------------------------------------------
# One polling round over every feed
# ---------------------------------------------------------------------------

def _ok(request_fn, url, data, parser, label):
    """Fetch one feed and parse it. Returns a feed record dict."""
    try:
        if data is None and parser is parse_dashboard:
            text, status, http_date, attempts = _request_text(request_fn, url)
            parsed = parser(html_to_text(text))
        elif data is None:
            payload, status, http_date, attempts = _request_json(request_fn, url)
            parsed = parser(payload)
        else:
            payload, status, http_date, attempts = _request_json(request_fn, url, data)
            parsed = parser(payload)
    except (FetchError, ValueError, http.client.IncompleteRead) as exc:
        status = getattr(exc, "status", None)
        return {"status": "error", "error": str(exc), "http_status": status,
                "attempts": getattr(exc, "attempts", 0)}
    record = {"status": "ok", "http_status": status, "attempts": attempts,
              "http_date": http_date, "parsed": parsed}
    return record


def collect_round(request_fn=None, fetched_utc=None):
    """Poll every feed once and return the raw round dict.

    One dead feed never stops the round: each feed is caught on its
    own and recorded with status "error". The caller (snapshot) turns
    the raw feeds into points, divergence, and alerts.

    Args:
        request_fn: Callable like request(url, data=None). Defaults to
            the real transport. Tests inject a fake here.
        fetched_utc: ISO timestamp for the round; defaults to now.
    """
    if request_fn is None:
        request_fn = request
    if fetched_utc is None:
        fetched_utc = utcnow_iso()
    feeds = {}

    feeds["dashboard"] = _ok(request_fn, DASHBOARD_URL, None, parse_dashboard, "dashboard")
    if feeds["dashboard"]["status"] == "ok":
        parsed = feeds["dashboard"]["parsed"]
        feeds["dashboard"]["source_timestamp"] = parse_dashboard_updated(
            parsed.get("dashboard_updated"))

    feeds["headline"] = _ok(request_fn, HEADLINE_URL, {}, parse_headline, "headline")
    if feeds["headline"]["status"] == "ok":
        feeds["headline"]["source_timestamp"] = parse_http_date(
            feeds["headline"].get("http_date"))

    feeds["exchanges"] = _ok(request_fn, EXCHANGES_URL, None, parse_exchanges, "exchanges")
    if feeds["exchanges"]["status"] == "ok":
        feeds["exchanges"]["source_timestamp"] = feeds["exchanges"]["parsed"].get("fetched_at")

    feeds["trade_643"] = _ok(request_fn, TRADE_PAIR_URL, {"id": TRADE_FUSD_PAIR_ID},
                             parse_trade_pair, "trade_643")
    if feeds["trade_643"]["status"] == "ok":
        feeds["trade_643"]["source_timestamp"] = feeds["trade_643"]["parsed"].get("updated_at")

    feeds["trade_745"] = _ok(request_fn, TRADE_PAIR_URL, {"id": TRADE_BTCX_PAIR_ID},
                             parse_trade_pair, "trade_745")
    if feeds["trade_745"]["status"] == "ok":
        feeds["trade_745"]["source_timestamp"] = feeds["trade_745"]["parsed"].get("updated_at")
    else:
        # Fallback: find the BTCX pair through the pairs page (page 1-based)
        # and retry the pair fetch with the id found there.
        try:
            payload, status, _date, attempts = _request_json(
                request_fn, TRADE_PAIRS_PAGE_URL,
                {"page": 1, "searchText": "BTCX", "whitelistedOnly": False,
                 "sortOption": "volume"})
            pairs = parse_trade_pairs_page(payload)
            found = [p for p in pairs
                     if p["first_code"] == "btcx" and p["second_code"] == "zano"]
            if found:
                feeds["trade_745"] = _ok(request_fn, TRADE_PAIR_URL,
                                         {"id": found[0]["id"]}, parse_trade_pair, "trade_745")
                if feeds["trade_745"]["status"] == "ok":
                    feeds["trade_745"]["source_timestamp"] = feeds["trade_745"]["parsed"].get("updated_at")
                    feeds["trade_745"]["found_via_pairs_page"] = True
        except (FetchError, ValueError):
            pass

    feeds["orderbook_643"] = _ok(request_fn, TRADE_ORDERS_URL, {"pairId": TRADE_FUSD_PAIR_ID},
                                 parse_orderbook, "orderbook_643")
    if feeds["orderbook_643"]["status"] == "ok":
        parsed = feeds["orderbook_643"]["parsed"]
        newest = [o["updated_at"] for o in parsed["orders"] if o.get("updated_at")]
        feeds["orderbook_643"]["source_timestamp"] = max(newest) if newest else None

    feeds["coingecko"] = _ok(request_fn, COINGECKO_URL, None, parse_coingecko, "coingecko")
    if feeds["coingecko"]["status"] == "ok":
        # simple/price returns no timestamp: staleness can only be
        # measured from the monitor's own fetch time, so the source
        # timestamp is None and the age is 0 at fetch time.
        feeds["coingecko"]["source_timestamp"] = None

    feeds["freedomswap"] = _ok(request_fn, FREEDOMSWAP_URL, None, parse_freedomswap, "freedomswap")
    if feeds["freedomswap"]["status"] == "ok":
        # No timestamp in the rates payload either; same rule as CoinGecko.
        feeds["freedomswap"]["source_timestamp"] = None

    return {"fetched_utc": fetched_utc, "feeds": feeds}
