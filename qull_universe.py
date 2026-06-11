"""QULL-specific universe filter.

Builds on base universe hygiene with QULL-optimized parameters:
- Price: $5.00 minimum
- Dollar volume: $5M minimum  
- Market cap: <$250B (increased from $50B per user request)
- Bars: 200 minimum
- ADR >= 4% (handled in scanner logic, not universe)
"""
from __future__ import annotations

from base_universe import BaseUniverseFilter, BaseUniverseRules


class QULLUniverseRules(BaseUniverseRules):
    """QULL-specific universe rules."""
    def __init__(self,
                 min_price: float = 5.0,
                 min_dollar_vol: float = 5_000_000,
                 max_market_cap: float = 250_000_000_000,
                 min_bars: int = 200):
        super().__init__()
        self.min_price = min_price
        self.min_dollar_vol = min_dollar_vol
        self.max_market_cap = max_market_cap
        self.min_bars = min_bars


class QULLUniverseFilter(BaseUniverseFilter):
    """Applies QULL-specific universe filters."""
    
    def __init__(self, rules: QULLUniverseRules | None = None, 
                 metadata: dict | None = None):
        super().__init__(rules, metadata)
        self.rules = rules or QULLUniverseRules()

    def filter(self, all_data: dict) -> dict:
        """Apply base filters + QULL-specific thresholds."""
        # First get symbols that pass base hygiene
        base_filtered = super().filter(all_data)
        
        # Apply QULL-specific thresholds
        passed: dict = {}
        for sym, data in base_filtered.items():
            if self._check_qull_rules(data):
                passed[sym] = data
            else:
                # Track why it was rejected at QULL level
                self.rejections.append((sym, self._get_qull_rejection_reason(data)))
        return passed

    def _check_qull_rules(self, data) -> bool:
        """Check QULL-specific criteria."""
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
            
        # Market cap check (increased limit per user request)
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

    def _get_qull_rejection_reason(self, data) -> str:
        """Get reason for QULL-specific rejection."""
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