#!/usr/bin/env python3
"""Run the High Tight Flag (HTF) scanner using existing cache.
Integrates the newly added HTF scanner without altering existing mq‑scanner code.
"""

import sys
from pathlib import Path
import pandas as pd

# Add project root to import path
PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))
# Add HTF scanner directory for overhead supply module
sys.path.insert(0, '/mnt/c/Users/therock/Desktop/htf_scanner')

# mq‑scanner utilities
from cache_reader import load_all_bars, load_fundamentals_metadata
from scan import OUTPUT_DIR, write_txt_only

# Load HTF scanner from the extracted folder
HTF_PATH = Path('/mnt/c/Users/therock/Desktop/htf_scanner/htf_scanner.py')
import importlib.util
spec = importlib.util.spec_from_file_location('htf_scanner', HTF_PATH)
htf_mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(htf_mod)
HTFScanner = htf_mod.HTFScanner
format_htf_results = htf_mod.format_htf_results

def _dailybars_to_df(dailybars):
    """Convert a DailyBars model to a pandas DataFrame expected by HTFScanner."""
    records = [
        {
            "date": b.date,
            "open": b.open,
            "high": b.high,
            "low": b.low,
            "close": b.close,
            "volume": b.volume,
        }
        for b in dailybars.bars
    ]
    df = pd.DataFrame(records)
    df.set_index('date', inplace=True)
    return df

def main():
    # Load cached bars (DailyBars objects)
    raw_data = load_all_bars()
    if not raw_data:
        print('Cache empty – nothing to scan')
        return
    # Convert to DataFrames for the scanner
    price_data = {sym: _dailybars_to_df(db) for sym, db in raw_data.items()}
    universe = list(price_data.keys())
    fundamentals = load_fundamentals_metadata()
    # Run HTF scanner (no market RS series needed)
    scanner = HTFScanner()
    results_df = scanner.scan(universe, price_data, fundamentals)
    if results_df.empty:
        print('HTF scanner found no setups')
        return
    txt = format_htf_results(results_df)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    write_txt_only('htf', txt)
    print('HTF results written to Desktop Scan outputs')

if __name__ == '__main__':
    main()
