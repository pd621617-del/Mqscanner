#!/usr/bin/env python3
"""Quick test to verify that all universe filters inherit the base ETF/ADR/Warrant filters."""

import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

from base_universe import REJECT_QUOTE_TYPES, REJECT_SECTORS
from pullback_universe import PullbackUniverseFilter
from qull_universe import QULLUniverseFilter
from minervini_universe import MinerviniUniverseFilter
from surf_universe import SurfUniverseFilter

def test_base_filters_exist():
    """Test that the base filters contain ETF, ADR, warrant, and financial exclusions."""
    assert 'etf' in REJECT_QUOTE_TYPES, "Base filter should reject ETFs"
    assert 'adr' in REJECT_QUOTE_TYPES, "Base filter should reject ADRs"
    assert 'warrant' in REJECT_QUOTE_TYPES, "Base filter should reject warrants"
    assert 'financial' in REJECT_SECTORS, "Base filter should reject financial sector"
    print("✓ Base universe filter contains required exclusions")

def test_strategy_filters_inherit_base():
    """Test that each strategy's filter inherits the base exclusions."""
    strategies = [
        ("Pullback", PullbackUniverseFilter),
        ("QULL", QULLUniverseFilter),
        ("Minervini", MinerviniUniverseFilter),
        ("Surf", SurfUniverseFilter),
    ]
    
    for name, FilterClass in strategies:
        filt = FilterClass()
        # Check that the filter's rules have the base attributes
        assert hasattr(filt.rules, 'exclude_adr'), f"{name} filter missing exclude_adr"
        assert hasattr(filt.rules, 'exclude_financials'), f"{name} filter missing exclude_financials"
        assert hasattr(filt.rules, 'exclude_non_common'), f"{name} filter missing exclude_non_common"
        # Check that the values are set to True (as in base)
        assert filt.rules.exclude_adr == True, f"{name} filter should exclude ADR"
        assert filt.rules.exclude_financials == True, f"{name} filter should exclude financials"
        assert filt.rules.exclude_non_common == True, f"{name} filter should exclude non-common"
        print(f"✓ {name} filter inherits base exclusions")

def test_filter_interface():
    """Test that each strategy's filter has the required interface."""
    strategies = [
        ("Pullback", PullbackUniverseFilter),
        ("QULL", QULLUniverseFilter),
        ("Minervini", MinerviniUniverseFilter),
        ("Surf", SurfUniverseFilter),
    ]
    
    for name, FilterClass in strategies:
        filt = FilterClass(metadata={})
        # Check that it has a filter method
        assert hasattr(filt, 'filter'), f"{name} filter missing filter method"
        # Check that it has a rejections attribute
        assert hasattr(filt, 'rejections'), f"{name} filter missing rejections attribute"
        print(f"✓ {name} filter has correct interface")

if __name__ == "__main__":
    print("Running universe filter inheritance tests...\n")
    try:
        test_base_filters_exist()
        test_strategy_filters_inherit_base()
        test_filter_interface()
        print("\n✓ All tests passed! Each strategy's filter properly inherits base ETF/ADR/Warrant exclusions.")
    except Exception as e:
        print(f"\n✗ Test failed: {e}")
        sys.exit(1)