from modules import data_fetcher


class _Resp:
    def __init__(self, payload, status=200):
        self._payload = payload
        self.status_code = status

    def json(self):
        return self._payload


class _FakeExchange:
    def fetch_ticker(self, pair):
        return {"last": 100.0, "high": 110.0, "low": 90.0,
                "quoteVolume": 1000.0, "percentage": 2.5}

    def fetch_funding_rate(self, pair):
        return {"fundingRate": 0.0001, "fundingDatetime": "2026-01-02T00:00:00Z"}

    def fetch_open_interest(self, pair):
        return {"openInterestAmount": 10.0, "openInterestValue": 1000.0}

    def fetch_order_book(self, pair, limit=20):
        return {"bids": [[99, 1]], "asks": [[100, 1]]}

    def fetch_ohlcv(self, pair, tf, limit=200):
        return [[1_700_000_000_000, 1, 2, 0.5, 1.5, 10]]


def test_ls_y_taker_ordenan_por_timestamp_y_castean_strings(monkeypatch):
    monkeypatch.setattr(data_fetcher.ccxt, "binance",
                        lambda *a, **k: _FakeExchange())

    ls_payload = [
        # oldest first; strings como los devuelve Binance
        {"timestamp": "1000", "longShortRatio": "0.80",
         "longAccount": "0.40", "shortAccount": "0.60"},
        {"timestamp": "3000", "longShortRatio": "1.75",
         "longAccount": "0.64", "shortAccount": "0.36"},
        {"timestamp": "2000", "longShortRatio": "1.10",
         "longAccount": "0.52", "shortAccount": "0.48"},
    ]
    taker_payload = [
        {"timestamp": "1000", "buySellRatio": "0.90",
         "buyVol": "10.5", "sellVol": "11.7"},
        {"timestamp": "3000", "buySellRatio": "1.40",
         "buyVol": "20.25", "sellVol": "14.46"},
        {"timestamp": "2000", "buySellRatio": "1.00",
         "buyVol": "15.0", "sellVol": "15.0"},
    ]
    top_payload = [
        {"timestamp": "1000", "longShortRatio": "1.0",
         "longAccount": "0.5", "shortAccount": "0.5"},
        {"timestamp": "3000", "longShortRatio": "2.2",
         "longAccount": "0.68", "shortAccount": "0.32"},
    ]

    def fake_get(url, params=None, timeout=10):
        if "globalLongShortAccountRatio" in url:
            return _Resp(ls_payload)
        if "takerlongshortRatio" in url:
            return _Resp(taker_payload)
        if "topLongShortAccountRatio" in url:
            return _Resp(top_payload)
        if "topLongShortPositionRatio" in url:
            return _Resp(top_payload)
        raise AssertionError(url)

    monkeypatch.setattr(data_fetcher.requests, "get", fake_get)

    out = data_fetcher.fetch_crypto_data.__wrapped__("BTC/USDT", "BTCUSDT")

    assert out["long_short_ratio"] == 1.75
    assert out["long_account_pct"] == 0.64
    assert out["short_account_pct"] == 0.36
    assert out["taker_buy_sell_ratio"] == 1.4
    assert out["taker_buy_vol"] == 20.25
    assert out["taker_sell_vol"] == 14.46
    assert out["top_trader_long_short_account"] == 2.2
    # tendencia cronológica oldest -> newest
    assert [x["ratio"] for x in out["long_short_trend_5h"]] == [0.8, 1.1, 1.75]
    assert all(isinstance(x["ratio"], float)
               for x in out["long_short_trend_5h"])
