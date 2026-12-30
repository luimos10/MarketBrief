from datetime import datetime, timedelta, timezone

from modules import data_fetcher
from modules.logbook import build_market_snapshot


class _Resp:
    def __init__(self, payload, status=200):
        self._payload = payload
        self.status_code = status

    def json(self):
        return self._payload


def _ms(ts):
    return int(ts.timestamp() * 1000)


def test_fallback_prefiere_bybit_y_no_usa_spot(monkeypatch):
    now = datetime(2026, 1, 2, 12, 0, tzinfo=timezone.utc)
    # 2 velas cerradas + 1 abierta (12:00-13:00 > now 12:00)
    kline_rows = [
        [_ms(datetime(2026, 1, 2, 12, 0, tzinfo=timezone.utc)),
         "101", "102", "100", "101.5", "5"],
        [_ms(datetime(2026, 1, 2, 11, 0, tzinfo=timezone.utc)),
         "100", "101", "99", "100.5", "4"],
        [_ms(datetime(2026, 1, 2, 10, 0, tzinfo=timezone.utc)),
         "99", "100", "98", "99.5", "3"],
    ]

    def fake_get(url, params=None, timeout=10):
        assert "data-api.binance.vision" not in url
        if "/v5/market/tickers" in url:
            return _Resp({"retCode": 0, "result": {"list": [{
                "lastPrice": "101.5", "highPrice24h": "102",
                "lowPrice24h": "98", "turnover24h": "12345",
                "price24hPcnt": "0.025", "fundingRate": "0.0002",
                "nextFundingTime": "1700000000000",
                "openInterest": "100", "openInterestValue": "10150",
            }]}})
        if "/v5/market/kline" in url:
            interval = (params or {}).get("interval")
            if interval == "60":
                return _Resp({"retCode": 0, "result": {"list": kline_rows}})
            # Resto de TFs: velas viejas cerradas (para pasar el gate de 1d).
            old = [[_ms(datetime(2025, 12, 20, 0, 0, tzinfo=timezone.utc)
                        - timedelta(days=i)), "100", "101", "99", "100", "5"]
                   for i in range(3)]
            return _Resp({"retCode": 0, "result": {"list": old}})
        if "/v5/market/account-ratio" in url:
            return _Resp({"retCode": 0, "result": [
                {"timestamp": "1000", "buyRatio": "0.5", "sellRatio": "0.5"},
                {"timestamp": "2000", "buyRatio": "0.6", "sellRatio": "0.4"},
            ]})
        raise AssertionError(url)

    monkeypatch.setattr(data_fetcher.requests, "get", fake_get)
    out = data_fetcher._fetch_bybit_perp("BTCUSDT", now_utc=now)

    assert out["_fallback_source"] == "bybit_linear"
    assert out["_futures_source"] == "bybit"
    assert out["precio"] == 101.5
    assert out["cambio_24h_pct"] == 2.5
    assert out["long_short_ratio"] == 1.5
    # 1h: 3 velas -> la de 12:00 quedó abierta -> 2 cerradas
    assert len(out["_ohlcv_1h_full"]) == 2
    assert out["_ohlcv_1h_full"][-1][0] == _ms(
        datetime(2026, 1, 2, 11, 0, tzinfo=timezone.utc))

    # El snapshot lo marca como perp (no spot).
    snap = build_market_snapshot({
        "crypto_derivatives": {"BTCUSDT": out},
        "traditional_markets": {}, "bias_scores": {},
    })
    assert snap["instruments"]["BTCUSDT"] == "perp"
    assert "bybit" in snap["sources"]["BTCUSDT"]


def test_fallback_cadena_bybit_luego_okx(monkeypatch):
    calls = []

    def fake_bybit(symbol, now_utc=None):
        calls.append("bybit")
        return {"error": "bybit caido"}

    def fake_okx(symbol, now_utc=None):
        calls.append("okx")
        return {"precio": 100.0, "_fallback_source": "okx_swap",
                "_futures_source": "okx"}

    monkeypatch.setattr(data_fetcher, "_fetch_bybit_perp", fake_bybit)
    monkeypatch.setattr(data_fetcher, "_fetch_okx_perp", fake_okx)
    out = data_fetcher._fetch_crypto_fallback("BTCUSDT")
    assert calls == ["bybit", "okx"]
    assert out["precio"] == 100.0

    calls.clear()
    monkeypatch.setattr(data_fetcher, "_fetch_bybit_perp",
                        lambda s, now_utc=None: (calls.append("bybit"),
                                                 {"error": "no"})[1])
    monkeypatch.setattr(data_fetcher, "_fetch_okx_perp",
                        lambda s, now_utc=None: (calls.append("okx"),
                                                 {"error": "no"})[1])
    out2 = data_fetcher._fetch_crypto_fallback("BTCUSDT")
    assert "error" in out2
    assert calls == ["bybit", "okx"]
    assert "data-api.binance.vision" not in str(out2)
