"""Minervini SEPA-specific universe filter.

Builds on base universe hygiene with SEPA-optimized parameters:
- Price: $15.00 minimum (higher quality stocks)
- Dollar volume: $75M minimum (higher liquidity)
- Market cap: No maximum (Minervini trades market leaders including mega-caps)
- Bars: 252 minimum (1 year of data for better SEPA analysis)
"""
from __future__ import annotations

from base_universe import BaseUniverseFilter, BaseUniverseRules


class MinerviniUniverseRules(BaseUniverseRules):
    """Minervini SEPA-specific universe rules."""
    def __init__(self,
                 min_price: float = 15.0,
                 min_dollar_vol: float = 75_000_000,
                 max_market_cap: float | None = None,
                 min_bars: int = 252):
        super().__init__()
        self.min_price = min_price
        self.min_dollar_vol = min_dollar_vol
        self.max_market_cap = max_market_cap
        self.min_bars = min_bars


class MinerviniUniverseFilter(BaseUniverseFilter):
    """Applies Minervini SEPA-specific universe filters."""
    
    def __init__(self, rules: MinerviniUniverseRules | None = None, 
                 metadata: dict | None = None):
        super().__init__(rules, metadata)
        self.rules = rules or MinerviniUniverseRules()

    def filter(self, all_data: dict) -> dict:
        """Apply base filters + Minervini-specific thresholds."""
        # First get symbols that pass base hygiene
        base_filtered = super().filter(all_data)
        
        # Apply Minervini-specific thresholds
        passed: dict = {}
        for sym, data in base_filtered.items():
            if self._check_minervini_rules(data):
                passed[sym] = data
            else:
                # Track why it was rejected at Minervini level
                self.rejections.append((sym, self._get_minervini_rejection_reason(data)))
        return passed

    def _check_minervini_rules(self, data) -> bool:
        """Check Minervini-specific criteria."""
        bars = data.bars
        if len(bars) < self.rules.min_bars:
            return False
            
        close = bars[-1].close
        if close < self.rules.min_price:
            return False
            
        # Dollar volume check
        from indicators import dollar_volume
        dv = dollar_volume(bars)
        if dv < self.rules.min_dollar_vol:
            return False
            
        # Market cap check (if available and if max is set)
        if self.rules.max_market_cap:
            market_cap = self._get_market_cap(data)
            if market_cap and market_cap > self.rules.max_market_cap:
                return False
                
        return True

    def _get_market_cap(self, data) -> float | None:
        """Extract market cap from metadata if available."""
        symbol = data.symbol.upper().strip()
        meta = self.metadata.get(symbol) or {}
        return self._to_float(meta.get("market_cap") or meta.get("marketCap"))

    def _get_minervini_rejection_reason(self, data) -> str:
        """Get reason for Minervini-specific rejection."""
        bars = data.bars
        close = bars[-1].close
        
        if len(bars) < self.rules.min_bars:
            return f"bars={len(bars)} < {self.rules.min_bars}"
        if close < self.rules.min_price:
            return f"price={close:.2f} < {self.rules.min_price}"
            
        from indicators import dollar_volume
        dv = dollar_volume(bars)
        if dv < self.rules.min_dollar_vol:
            return f"dollar_vol={dv:.0f} < {self.rules.min_dollar_vol}"
            
        market_cap = self._get_market_cap(data)
        if self.rules.max_market_cap and market_cap:
            if market_cap > self.rules.max_market_cap:
                return f"market_cap={market_cap:.0f} > {self.rules.max_market_cap}"
                
        return "unknown"

    @staticmethod
    def _to_float(value) -> float | None:
        if value in (None, ""):
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            return None