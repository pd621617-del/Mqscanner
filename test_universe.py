#!/usr/bin/env python3
"""Test that all universe filters inherit ETF/ADR/Warrant filters from base."""

from base_universe import BaseUniverseFilter, BaseUniverseRules
from pullback_universe import PullbackUniverseFilter
from qull_universe import QULLUniverseFilter
from minervini_universe import MinerviniUniverseFilter
from surf_universe import SurfUniverseFilter

def test_filters():
    print("Base universe rules:")
    rules = BaseUniverseRules()
    print(f"  exclude_financials: {rules.exclude_financials}")
    print(f"  exclude_adr: {rules.exclude_adr}")
    print(f"  exclude_non_common: {rules.exclude_non_common}")
    print()
    
    # Import the reject lists to check
    from base_universe import REJECT_QUOTE_TYPES, REJECT_SECTORS
    print("ETF/ADR/Warrant filters in base:")
    print(f"  REJECT_QUOTE_TYPES contains etf: {'etf' in REJECT_QUOTE_TYPES}")
    print(f"  REJECT_QUOTE_TYPES contains adr: {'adr' in REJECT_QUOTE_TYPES}")
    print(f"  REJECT_QUOTE_TYPES contains warrant: {'warrant' in REJECT_QUOTE_TYPES}")
    print(f"  REJECT_SECTORS contains financial: {'financial' in REJECT_SECTORS}")
    print()
    
    print("Testing filter inheritance:")
    pb_filter = PullbackUniverseFilter()
    print(f"Pullback filter has base rules: {hasattr(pb_filter, 'rules')}")
    print(f"Pullback filter exclude_adr: {pb_filter.rules.exclude_adr}")
    
    qull_filter = QULLUniverseFilter()
    print(f"QULL filter exclude_adr: {qull_filter.rules.exclude_adr}")
    
    mni_filter = MinerviniUniverseFilter()
    print(f"Minervini filter exclude_adr: {mni_filter.rules.exclude_adr}")
    
    surf_filter = SurfUniverseFilter()
    print(f"Surf filter exclude_adr: {surf_filter.rules.exclude_adr}")
    
    # Test that they all have the same core rejections
    print("\nAll filters should reject ETFs, ADRs, warrants:")
    filters = [
        ("Pullback", pb_filter),
        ("QULL", qull_filter),
        ("Minervini", mni_filter),
        ("Surf", surf_filter)
    ]
    
    for name, filt in filters:
        print(f"{name:12} - exclude_adr: {filt.rules.exclude_adr}, "
              f"exclude_financials: {filt.rules.exclude_financials}, "
              f"exclude_non_common: {filt.rules.exclude_non_common}")

if __name__ == "__main__":
    test_filters()