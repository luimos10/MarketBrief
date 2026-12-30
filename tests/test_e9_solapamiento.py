from modules.evaluator import (
    EVAL_VERSION,
    _select_non_overlapping_rows,
    _wilson_ci,
    build_perf_payload,
)


def _row(ts, asset="BTC", dr="win", horizon=24):
    return {
        "eval_version": EVAL_VERSION,
        "asset": asset,
        "timestamp": ts,
        "horizon_hours": horizon,
        "direction_result": dr,
        "filled": True,
        "hit": dr == "win",
        "outcome": "tp1" if dr == "win" else "stop",
        "r_realized": 1.0 if dr == "win" else -1.0,
    }


def test_no_solapado_ventanas_a_6h_y_24h():
    base = "2026-01-01T00:00:00Z"
    rows_6h = [
        _row(base, dr="win"),
        _row("2026-01-01T06:00:00Z", dr="loss"),
    ]
    selected = _select_non_overlapping_rows(rows_6h)
    assert len(selected) == 1 and selected[0]["direction_result"] == "win"

    rows_24h = [
        _row(base, dr="win"),
        _row("2026-01-02T00:00:00Z", dr="loss"),
    ]
    selected = _select_non_overlapping_rows(rows_24h)
    assert len(selected) == 2

    rows_23h = [
        _row(base, dr="win"),
        _row("2026-01-01T23:00:00Z", dr="loss"),
    ]
    assert len(_select_non_overlapping_rows(rows_23h)) == 1

    # Una fila sin timestamp no entra en la muestra no solapada.
    no_ts = _row(base)
    no_ts.pop("timestamp")
    assert _select_non_overlapping_rows([no_ts]) == []


def test_perf_payload_reporta_n_calls_n_eff_y_wilson_sobre_n_eff():
    rows = [
        _row("2026-01-01T00:00:00Z", "BTC", "win"),
        _row("2026-01-01T06:00:00Z", "BTC", "loss"),
        _row("2026-01-02T00:00:00Z", "BTC", "win"),
        _row("2026-01-01T00:00:00Z", "ETH", "loss"),
        _row("2026-01-01T06:00:00Z", "ETH", "win"),
    ]
    agg = build_perf_payload(rows)["aggregated"]

    btc = agg["by_asset"]["BTC"]["direction_filled"]
    assert btc["n"] == 3
    no_btc = btc["non_overlap"]
    assert no_btc["n_calls"] == 3
    assert no_btc["n_eff"] == 2
    assert no_btc["win"] == 2 and no_btc["loss"] == 0
    assert no_btc["win_rate"] == 100.0
    assert no_btc["win_ci95"] == _wilson_ci(2, 2)
    assert no_btc["sample_insufficient"] is True

    eth = agg["by_asset"]["ETH"]["direction_filled"]
    assert eth["n"] == 2
    no_eth = eth["non_overlap"]
    assert no_eth["n_calls"] == 2
    assert no_eth["n_eff"] == 1
    assert no_eth["win"] == 0 and no_eth["loss"] == 1

    overall = agg["direction_filled"]
    assert overall["n"] == 5
    no_all = overall["non_overlap"]
    assert no_all["n_calls"] == 5
    assert no_all["n_eff"] == 3
    assert no_all["rule"] == "union_greedy_no_overlap_by_asset"
    assert no_all["win"] == 2 and no_all["loss"] == 1
    assert no_all["win_rate"] == 66.7
    assert no_all["win_ci95"] == _wilson_ci(2, 3)
    assert no_all["sample_insufficient"] is True
