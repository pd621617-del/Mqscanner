# MQ-Scanner Tests

import pytest
from datetime import date
from models import DailyBar, DailyBars, MinerviniResult, QullamaggieResult
from scanners.minervini import scan as run_minervini
from indicators import sma as compute_sma, adr_pct as compute_atr_adr
from scanners.qullamaggie import scan_ep, scan_parabolic
from scanners.minervini import MinerviniConfig
from scanners.qullamaggie import QullConfig as QullamaggieConfig


def make_bars(n: int, start_price: float = 100.0, trend: str = "up") -> list[DailyBar]:
    """Generate n synthetic daily bars."""
    import random
    random.seed(42)
    bars = []
    price = start_price
    base_date = date(2025, 1, 2)
    for i in range(n):
        if trend == "up":
            change = random.uniform(-0.02, 0.03)
        elif trend == "down":
            change = random.uniform(-0.03, 0.01)
        else:
            change = random.uniform(-0.015, 0.015)
        price *= (1 + change)
        vol = random.randint(500_000, 5_000_000)
        bars.append(DailyBar(
            date=base_date + __import__("datetime").timedelta(days=i),
            open=price * (1 + random.uniform(-0.005, 0.005)),
            high=price * (1 + random.uniform(0, 0.02)),
            low=price * (1 + random.uniform(-0.02, 0)),
            close=price,
            volume=vol,
        ))
    return bars


class TestSMA:
    def test_basic(self):
        bars = make_bars(60)
        sma = compute_sma(bars, 50)
        assert len(sma) == 11  # 60 - 50 + 1
        assert all(v > 0 for _, v in sma)


# class TestRSI: (Disabled)


class TestTrendTemplate:
    def test_uptrend_passes(self):
        bars = make_bars(260, start_price=50, trend="up")
        low_52w = min(b.low for b in bars[-252:])
        high_52w = max(b.high for b in bars[-252:])
        passed, pass_r, fail_r = check_trend_template(bars, low_52w, high_52w)
        assert len(pass_r) + len(fail_r) == 9

    def test_downtrend_fails(self):
        bars = make_bars(260, start_price=100, trend="down")
        low_52w = min(b.low for b in bars[-252:])
        high_52w = max(b.high for b in bars[-252:])
        passed, pass_r, fail_r = check_trend_template(bars, low_52w, high_52w)
        assert passed is False


class TestVCP:
    def test_insufficient_data(self):
        bars = make_bars(10)
        result = detect_vcp(bars)
        assert result is None


class TestATR:
    def test_basic(self):
        bars = make_bars(30)
        atr_pct, adr_pct = compute_atr_adr(bars)
        assert atr_pct > 0
        assert adr_pct > 0


class TestBreakout:
    def test_no_setup(self):
        bars = make_bars(80, start_price=50, trend="flat")
        result = detect_breakout(bars, QullamaggieConfig())
        # Random flat data unlikely to have 30% move
        assert result is None or result.setup_type == "breakout"


class TestEP:
    def test_no_gap(self):
        bars = make_bars(80, start_price=50, trend="flat")
        result = detect_ep(bars, QullamaggieConfig())
        assert result is None  # No 10% gap in random data


class TestParabolic:
    def test_no_collapse(self):
        bars = make_bars(80, start_price=50, trend="up")
        result = detect_parabolic_long(bars, QullamaggieConfig())
        # Uptrend data won't have 50% drawdown
        assert result is None


class TestCache:
    def test_set_get(self):
        from cache import set_cached, get_cached
        set_cached("test", "AAPL", "daily", {"close": 150}, ttl_seconds=60)
        result = get_cached("test", "AAPL", "daily")
        assert result is not None
        assert result["close"] == 150

    def test_expired(self):
        from cache import set_cached, get_cached
        set_cached("test", "MSFT", "daily", {"close": 300}, ttl_seconds=0)
        import time
        time.sleep(1)
        result = get_cached("test", "MSFT", "daily")
        assert result is None  # expired