"""Shared universe hygiene filters.

The scanner should only score liquid US common stocks. Refresh/prescreen can
collect broader metadata, but scan-time filtering must stay cache-only and
never fetch live data.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from indicators import dollar_volume
from models import DailyBars


MIN_PRICE_DEFAULT = 3.0
MIN_DOLLAR_VOL_DEFAULT = 5_000_000
MIN_BARS_DEFAULT = 200
MAX_MARKET_CAP_DEFAULT = 500_000_000_000
MIN_VOLUME_DEFAULT = 1000000

REJECT_QUOTE_TYPES = {
    "adr",
    "cef",
    "closed-end fund",
    "etf",
    "etn",
    "fund",
    "mutualfund",
    "preferred",
    "reit",
    "right",
    "spac",
    "trust",
    "unit",
    "warrant",
}

REJECT_SECTORS = {
    "finance",
    "financial",
    "financial services",
}

BAD_DOT_SUFFIXES = {
    "U",
    "WS",
    "WT",
    "W",
    "RT",
    "R",
    "UN",
    "CL",
    "PR",
}

BAD_PLAIN_SUFFIXES = (
    "WS",
    "WT",
    "RT",
    "UN",
)


@dataclass
class UniverseRules:
    min_price: float = MIN_PRICE_DEFAULT
    min_dollar_vol: float = MIN_DOLLAR_VOL_DEFAULT
    min_bars: int = MIN_BARS_DEFAULT
    max_market_cap: float | None = MAX_MARKET_CAP_DEFAULT
    min_volume: int = MIN_VOLUME_DEFAULT
    exclude_financials: bool = True
    exclude_adr: bool = True
    exclude_non_common: bool = True


class UniverseFilter:
    def __init__(self, rules: UniverseRules | None = None, metadata: dict[str, Any] | None = None):
        self.rules = rules or UniverseRules()
        self.metadata = metadata or {}
        self.rejections: list[tuple[str, str]] = []

    def filter(self, all_data: dict[str, DailyBars]) -> dict[str, DailyBars]:
        passed: dict[str, DailyBars] = {}
        self.rejections = []
        for sym, data in all_data.items():
            ok, reason = self.check(data)
            if ok:
                passed[sym] = data
            else:
                self.rejections.append((sym, reason))
        return passed

    def check(self, data: DailyBars) -> tuple[bool, str]:
        sym = data.symbol.upper().strip()
        bars = data.bars

        if not sym:
            return False, "blank symbol"

        # Immediate reject for dotted tickers or explicit multi-letter suffixes
        if self._bad_symbol_shape(sym):
            return False, f"non-common ticker suffix: {sym}"

        # Conservative handling for single-letter suffixes (W, U): require metadata
        meta = self.metadata.get(sym) or self.metadata.get(data.symbol) or {}
        if self._looks_like_single_letter_suffix(sym):
            qt = str(meta.get("quote_type") or meta.get("quoteType") or "").strip().lower()
            country = str(meta.get("country") or "").strip().lower()
            if not meta or qt in REJECT_QUOTE_TYPES or (country and country not in {"united states", "usa", "us"}):
                return False, f"single-letter-suffix and metadata indicates non-common or missing: {sym}"

        if len(bars) < self.rules.min_bars:
            return False, f"bars={len(bars)} < {self.rules.min_bars}"
        if not bars:
            return False, "no bars"

        close = bars[-1].close
        if close <= 0 or bars[-1].volume <= 0:
            return False, "close <= 0 or volume <= 0"
        if close < self.rules.min_price:
            return False, f"price={close:.2f} < {self.rules.min_price:.0f}"

        dv = dollar_volume(bars)
        if dv < self.rules.min_dollar_vol:
            return False, f"dollar_vol={dv:.0f} < {self.rules.min_dollar_vol:.0f}"

        avg_vol = sum(b.volume for b in bars[-20:]) / min(20, len(bars))
        if avg_vol < self.rules.min_volume:
            return False, f"avg_vol={avg_vol:.0f} < {self.rules.min_volume}"

        meta_reason = self._metadata_rejection(sym, meta)
        if meta_reason:
            return False, meta_reason

        return True, ""

    def write_rejections(self, output_dir: Path, scan_date: date | None = None) -> Path | None:
        if not self.rejections:
            return None
        scan_date = scan_date or date.today()
        output_dir.mkdir(parents=True, exist_ok=True)
        path = output_dir / f"universe_rejections_{scan_date.strftime('%Y%m%d')}.csv"
        lines = ["ticker,reason"]
        for sym, reason in self.rejections:
            safe_reason = reason.replace(",", ";")
            lines.append(f"{sym},{safe_reason}")
        path.write_text("\n".join(lines))
        return path

    def _metadata_rejection(self, sym: str, meta: dict[str, Any]) -> str:
        if not meta:
            return ""

        quote_type = str(meta.get("quote_type") or meta.get("quoteType") or meta.get("type") or "").strip().lower()
        sector = str(meta.get("sector") or "").strip().lower()
        country = str(meta.get("country") or "").strip().lower()
        market_cap = _to_float(meta.get("market_cap") or meta.get("marketCap"))

        if self.rules.exclude_non_common and quote_type in REJECT_QUOTE_TYPES:
            return f"quote_type={quote_type}"
        if self.rules.exclude_financials and sector in REJECT_SECTORS:
            return f"sector={sector}"
        if self.rules.exclude_adr and country and country not in {"united states", "usa", "us"}:
            return f"country={country}"
        if self.rules.max_market_cap and market_cap and market_cap > self.rules.max_market_cap:
            return f"market_cap={market_cap:.0f} > {self.rules.max_market_cap:.0f}"

        return ""

    @staticmethod
    def _bad_symbol_shape(sym: str) -> bool:
        if "." in sym:
            suffix = sym.rsplit(".", 1)[-1]
            return True
        # Reject obvious suffixes only for short tickers that are likely
        # allocation/unit/warrant style symbols (e.g. 'ABC-W', 'ABCU', 'A.WS').
        # Long corporate tickers ending with common letters (e.g. 'ARW', 'LOW')
        # should NOT be rejected by shape alone.
        if len(sym) <= 5:
            for suffix in BAD_PLAIN_SUFFIXES:
                base_len = len(sym) - len(suffix)
                if base_len >= 1 and base_len <= 4 and sym.endswith(suffix):
                    return True
            # single-letter U suffix rejection only for very short tickers (<=4)
            if len(sym) <= 4 and sym.endswith("U"):
                return True
        return False

    @staticmethod
    def _looks_like_single_letter_suffix(sym: str) -> bool:
        # Heuristic: single trailing letter 'W' or 'U' that could be warrant/unit.
        # Only consider short tickers as suspects (<=5 chars).
        if len(sym) <= 5 and len(sym) >= 2:
            last = sym[-1]
            if last in {"W", "U"}:
                return True
        return False


def _to_float(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def filter_universe(
    all_data: dict[str, DailyBars],
    min_price: float = MIN_PRICE_DEFAULT,
    min_dollar_vol: float = MIN_DOLLAR_VOL_DEFAULT,
    min_bars: int = MIN_BARS_DEFAULT,
) -> tuple[dict[str, DailyBars], list[tuple[str, str]]]:
    """Backward-compatible wrapper used by older scanner code."""
    filt = UniverseFilter(UniverseRules(
        min_price=min_price,
        min_dollar_vol=min_dollar_vol,
        min_bars=min_bars,
    ))
    passed = filt.filter(all_data)
    return passed, filt.rejections
