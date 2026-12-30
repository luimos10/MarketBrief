import pandas as pd

from modules.indicators import rsi


def test_rsi_racha_alcista_sin_perdidas_da_100():
    s = pd.Series([100 + i for i in range(40)], dtype=float)
    assert rsi(s, 14).iloc[-1] == 100.0


def test_rsi_racha_bajista_sin_ganancias_da_0():
    s = pd.Series([200 - i for i in range(40)], dtype=float)
    assert rsi(s, 14).iloc[-1] == 0.0


def test_rsi_sin_variacion_da_50():
    s = pd.Series([100.0] * 40)
    assert rsi(s, 14).iloc[-1] == 50.0


def test_rsi_serie_mixta_sigue_entre_0_y_100():
    s = pd.Series([100, 101, 100, 102, 101, 103] * 10, dtype=float)
    val = rsi(s, 14).iloc[-1]
    assert 0.0 < val < 100.0
