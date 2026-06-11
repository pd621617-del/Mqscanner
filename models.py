"""Pydantic data models — shared contracts between scanners and providers."""

from __future__ import annotations
from datetime import date, datetime
from typing import Optional
from pydantic import BaseModel, Field


class DailyBar(BaseModel):
    date: date
    open: float
    high: float
    low: float
    close: float
    volume: int

class DailyBars(BaseModel):
    symbol: str
    bars: list[DailyBar]
    provider: str = "yfinance"
    fetched_at: datetime = Field(default_factory=datetime.utcnow)

class Fundamentals(BaseModel):
    symbol: str
    market_cap: Optional[float] = None      # from yfinance info
    eps_growth_yoy: Optional[float] = None
    revenue_growth_yoy: Optional[float] = None
    roe: Optional[float] = None
    net_margin: Optional[float] = None
    debt_to_equity: Optional[float] = None
    piotroski_fscore: Optional[int] = None
    earnings_date: Optional[date] = None    # next earnings date (for EP catalyst check)
    country: Optional[str] = None           # Company headquarters country (excludes non-US)
    sector: Optional[str] = None
    industry: Optional[str] = None
    quote_type: Optional[str] = None
    provider: str = "yfinance"
    fetched_at: datetime = Field(default_factory=datetime.utcnow)

class NewsCatalyst(BaseModel):
    symbol: str
    date: date
    headline: str
    catalyst_type: str  # earnings, fda, contract, guidance, sector_ep
    source: str = ""
    url: str = ""

class MinerviniResult(BaseModel):
    symbol: str
    price: float
    setup_score: float                    # 0-100 composite
    trend_template_pass: bool
    rs_rank: Optional[int] = None
    rs_3m: Optional[float] = None
    rs_6m: Optional[float] = None
    rs_12m: Optional[float] = None
    ma_50: Optional[float] = None
    ma_150: Optional[float] = None
    ma_200: Optional[float] = None
    pct_above_52w_low: Optional[float] = None
    pct_below_52w_high: Optional[float] = None
    base_weeks: Optional[int] = None
    base_depth_pct: Optional[float] = None
    contraction_count: Optional[int] = None
    tightness_score: Optional[float] = None
    volume_dryup_score: Optional[float] = None
    pivot_price: Optional[float] = None
    distance_to_pivot_pct: Optional[float] = None
    breakout_volume_ratio: Optional[float] = None
    atr_pct: Optional[float] = None
    adr_pct: Optional[float] = None
    entry_price: Optional[float] = None       # pivot price (SEPA buy point)
    suggested_stop: Optional[float] = None
    target_price: Optional[float] = None       # entry + 2 * (entry - stop)
    stop_distance_pct: Optional[float] = None
    fundamental_score: Optional[float] = None
    earnings_growth_yoy: Optional[float] = None
    sales_growth_yoy: Optional[float] = None
    pass_reasons: list[str] = Field(default_factory=list)
    fail_reasons: list[str] = Field(default_factory=list)
    notes: str = ""

class QullamaggieResult(BaseModel):
    symbol: str
    setup_type: str                       # breakout, ep, parabolic
    setup_category: Optional[str] = None  # COILS (forming) or MOMENTUM (triggered)
    setup_score: float                    # 0-100
    price: float
    entry_price: Optional[float] = None       # buy point per methodology
    gap_pct: Optional[float] = None       # EP only
    volume_ratio: Optional[float] = None
    perf_1m: Optional[float] = None
    perf_3m: Optional[float] = None
    perf_6m: Optional[float] = None
    leader_percentile: Optional[float] = None
    move_pct: Optional[float] = None      # prior move for breakout
    move_days: Optional[int] = None
    green_day_count: Optional[int] = None  # parabolic
    consolidation_days: Optional[int] = None
    range_tightness: Optional[float] = None
    ma_10: Optional[float] = None
    ma_20: Optional[float] = None
    ma_50: Optional[float] = None
    distance_to_ma10_pct: Optional[float] = None
    distance_to_ma20_pct: Optional[float] = None
    atr_pct: Optional[float] = None
    adr_pct: Optional[float] = None
    suggested_stop: Optional[float] = None
    target_price: Optional[float] = None       # entry + 2 * (entry - stop)
    stop_distance_pct: Optional[float] = None
    risk_flag: Optional[str] = None
    ema_10: Optional[float] = None         # 10-period EMA (trailing exit)
    ema_20: Optional[float] = None         # 20-period EMA (trailing exit)
    sma_200: Optional[float] = None        # 200-day SMA
    sma_200_slope: Optional[float] = None  # daily slope % of 200ma
    pct_below_52w_high: Optional[float] = None  # distance from 52-week high
    catalyst_type: Optional[str] = None   # EP only
    notes: str = ""

class ScannerOutput(BaseModel):
    scan_date: date
    regime: str = ""
    minervini_candidates: list[MinerviniResult] = Field(default_factory=list)
    minervini_rejected: list[MinerviniResult] = Field(default_factory=list)
    qull_breakout: list[QullamaggieResult] = Field(default_factory=list)
    qull_ep: list[QullamaggieResult] = Field(default_factory=list)
    qull_parabolic_long: list[QullamaggieResult] = Field(default_factory=list)
    universe_size: int = 0
    scan_seconds: float = 0.0
