"""Base universe hygiene filters - shared across all strategies.

Contains only the core rules that apply universally:
- No ETFs/ETNs/CEFs/etc.
- Proper ticker formatting (no invalid suffixes)
- Basic data validation
- Core exclusions (financials, ADR if desired)

Strategy-specific filters should inherit from this and add
their own liquidity/price/market cap requirements.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from indicators import dollar_volume
from models import DailyBars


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
class BaseUniverseRules:
    """Core rules that apply to all strategies."""
    exclude_financials: bool = True
    exclude_adr: bool = True
    exclude_non_common: bool = True


class BaseUniverseFilter:
    """Applies only core hygiene filters shared by all strategies."""
    
    def __init__(self, rules: BaseUniverseRules | None = None, metadata: dict[str, Any] | None = None):
        self.rules = rules or BaseUniverseRules()
        self.metadata = metadata or {}
        self.rejections: list[tuple[str, str]] = []

    def filter(self, all_data: dict[str, DailyBars]) -> dict[str, DailyBars]:
        """Apply core hygiene filters only."""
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
        """Check if symbol passes core hygiene rules."""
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

        if len(bars) < 1:  # Minimum bar check handled by subclasses
            return False, f"bars={len(bars)} < 1"
        if not bars:
            return False, "no bars"

        close = bars[-1].close
        if close <= 0 or bars[-1].volume <= 0:
            return False, "close <= 0 or volume <= 0"

        # Core price/volume checks - minimums handled by subclasses
        # These are kept as sanity checks only
        if close < 0.01:  # Absolute floor
            return False, f"price={close:.2f} < 0.01"
        
        dv = dollar_volume(bars)
        if dv < 1000:  # Absolute floor - $1k/day
            return False, f"dollar_vol={dv:.0f} < 1000"

        avg_vol = sum(b.volume for b in bars[-20:]) / min(20, len(bars))
        if avg_vol < 1000:  # Absolute floor
            return False, f"avg_vol={avg_vol:.0f} < 1000"

        meta_reason = self._metadata_rejection(sym, meta)
        if meta_reason:
            return False, meta_reason

        return True, ""

    def write_rejections(self, output_dir: str) -> str | None:
        """Write rejection reasons to CSV file."""
        if not self.rejections:
            return None
        import os
        from datetime import date
        
        os.makedirs(output_dir, exist_ok=True)
        path = os.path.join(output_dir, f"universe_rejections_{date.today().strftime('%Y%m%d')}.csv")
        lines = ["ticker,reason"]
        for sym, reason in self.rejections:
            safe_reason = reason.replace(",", ";")
            lines.append(f"{sym},{safe_reason}")
        with open(path, "w") as f:
            f.write("\n".join(lines))
        return path

    def _metadata_rejection(self, sym: str, meta: dict[str, Any]) -> str:
        """Check metadata-based rejections."""
        if not meta:
            return ""

        quote_type = str(meta.get("quote_type") or meta.get("quoteType") or meta.get("type") or "").strip().lower()
        sector = str(meta.get("sector") or "").strip().lower()
        country = str(meta.get("country") or "").strip().lower()
        market_cap = self._to_float(meta.get("market_cap") or meta.get("marketCap"))

        if self.rules.exclude_non_common and quote_type in REJECT_QUOTE_TYPES:
            return f"quote_type={quote_type}"
        if self.rules.exclude_financials and sector in REJECT_SECTORS:
            return f"sector={sector}"
        if self.rules.exclude_adr and country and country not in {"united states", "usa", "us"}:
            return f"country={country}"

        return ""

    @staticmethod
    def _bad_symbol_shape(sym: str) -> bool:
        if "." in sym:
            return True
        # Reject obvious suffixes only for short tickers
        if len(sym) <= 5:
            for suffix in BAD_PLAIN_SUFFIXES:
                base_len = len(sym) - len(suffix)
                if base_len >= 1 and base_len <= 4 and sym.endswith(suffix):
                    return True
            if len(sym) <= 4 and sym.endswith("U"):
                return True
        return False

    @staticmethod
    def _looks_like_single_letter_suffix(sym: str) -> bool:
        if len(sym) <= 5 and len(sym) >= 2:
            last = sym[-1]
            if last in {"W", "U"}:
                return True
        return False

    @staticmethod
    def _to_float(value: Any) -> float | None:
        if value in (None, ""):
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            return None