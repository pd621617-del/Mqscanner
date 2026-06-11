#!/usr/bin/env python3
"""
Forward test using dated caches and saved scanner outputs.
For each date D in the backtest_outputs folder, we:
  1. Load cache for D (market_data_D.db) to get universe and close prices as of D.
  2. Read scanner TXT files for surf and pullback from backtest_outputs/D/.
  3. Extract tickers.
  4. For each ticker, load cache for D+5 (if exists) to get close price as of D+5.
  5. Compute return = (close_D+5 - close_D) / close_D * 100.
  6. Record results.
We'll also compute for D+1, D+3 etc. but let's do 5-day forward.
"""
import sys, os, shutil, datetime, csv
from pathlib import Path

PROJ = Path('/home/hermes/projects/mq-scanner')
CACHE_DIR = PROJ / 'cache'
BACKTEST_ROOT = PROJ / 'backtest_outputs'
RESULTS_DIR = PROJ / 'forward_test_results_dated'
RESULTS_DIR.mkdir(parents=True, exist_ok=True)

def load_cache(date_str):
    """Temporarily replace market_data.db with the dated cache, load universe, then restore."""
    dated_db = CACHE_DIR / f'market_data_{date_str}.db'
    if not dated_db.exists():
        print(f'Cache not found for {date_str}')
        return None
    # Backup current
    backup = CACHE_DIR / 'market_data.db.backup_tmp'
    shutil.copy2(CACHE_DIR / 'market_data.db', backup)
    try:
        shutil.copy2(dated_db, CACHE_DIR / 'market_data.db')
        # Load universe
        sys.path.insert(0, str(PROJ))
        from cache_reader import load_all_bars
        universe = load_all_bars()
        return universe
    finally:
        # Restore
        shutil.copy2(backup, CACHE_DIR / 'market_data.db')
        backup.unlink(missing_ok=True)

def extract_tickers_from_surf_txt(path):
    tickers = []
    if not path.exists():
        return tickers
    with open(path, 'r') as f:
        lines = f.readlines()
    in_data = False
    for line in lines:
        if line.startswith('----'):
            in_data = True
            continue
        if in_data and line.strip() == '':
            break
        if in_data:
            parts = line.split()
            if len(parts) >= 2:
                ticker = parts[1].split('[')[0]
                tickers.append(ticker)
    return tickers

def extract_tickers_from_pullback_txt(path):
    tickers = []
    if not path.exists():
        return tickers
    with open(path, 'r') as f:
        lines = f.readlines()
    in_data = False
    for line in lines:
        if line.startswith('----'):
            in_data = True
            continue
        if in_data and line.strip() == '':
            break
        if in_data:
            parts = line.split()
            if parts:
                ticker = parts[0]
                tickers.append(ticker)
    return tickers

def main():
    # Get list of date folders in backtest_outputs
    date_folders = []
    for entry in os.listdir(BACKTEST_ROOT):
        path = BACKTEST_ROOT / entry
        if path.is_dir() and len(entry) == 8 and entry.isdigit():
            date_folders.append(entry)
    date_folders.sort()
    print(f'Found date folders: {date_folders}')
    
    all_results = []
    for date_str in date_folders:
        print(f'\\n=== Processing {date_str} ===')
        # Load cache for this date
        universe = load_cache(date_str)
        if universe is None:
            continue
        # Get close prices as of this date
        close_as_of = {sym: data.bars[-1].close for sym, data in universe.items() if data.bars}
        # Define target date (date_str + 5 days)
        try:
            dt = datetime.datetime.strptime(date_str, '%Y%m%d')
            target_dt = dt + datetime.timedelta(days=5)
            target_str = target_dt.strftime('%Y%m%d')
        except Exception as e:
            print(f'Error computing target date: {e}')
            continue
        # Load cache for target date if exists
        target_universe = load_cache(target_str)
        if target_universe is None:
            print(f'No cache for target date {target_str}, skipping forward return for {date_str}')
            # We could still record signals but no forward return.
            continue
        close_as_of_target = {sym: data.bars[-1].close for sym, data in target_universe.items() if data.bars}
        # Parse scanner outputs
        surf_txt = BACKTEST_ROOT / date_str / f'surf_{date_str}.txt'
        pullback_txt = BACKTEST_ROOT / date_str / f'pullback_{date_str}.txt'
        # If not found with exact name, try to find any surf/txt file
        if not surf_txt.exists():
            surf_candidates = list((BACKTEST_ROOT / date_str).glob('surf_*.txt'))
            if surf_candidates:
                surf_txt = surf_candidates[0]
        if not pullback_txt.exists():
            pullback_candidates = list((BACKTEST_ROOT / date_str).glob('pullback_*.txt'))
            if pullback_candidates:
                pullback_txt = pullback_candidates[0]
        surf_tickers = extract_tickers_from_surf_txt(surf_txt)
        pullback_tickers = extract_tickers_from_pullback_txt(pullback_txt)
        print(f'  Surf signals: {len(surf_tickers)}')
        print(f'  Pullback signals: {len(pullback_tickers)}')
        # Process surf
        for ticker in surf_tickers:
            if ticker not in close_as_of:
                continue
            entry = close_as_of[ticker]
            if ticker not in close_as_of_target:
                # maybe delisted or not in target cache
                continue
            exit_price = close_as_of_target[ticker]
            ret = (exit_price - entry) / entry * 100
            all_results.append({
                'date': date_str,
                'scanner': 'surf',
                'ticker': ticker,
                'entry': entry,
                'exit': exit_price,
                'return_pct': ret,
                'days_ahead': 5
            })
        # Process pullback
        for ticker in pullback_tickers:
            if ticker not in close_as_of:
                continue
            entry = close_as_of[ticker]
            if ticker not in close_as_of_target:
                continue
            exit_price = close_as_of_target[ticker]
            ret = (exit_price - entry) / entry * 100
            all_results.append({
                'date': date_str,
                'scanner': 'pullback',
                'ticker': ticker,
                'entry': entry,
                'exit': exit_price,
                'return_pct': ret,
                'days_ahead': 5
            })
    # Write results
    results_csv = RESULTS_DIR / 'forward_test_results.csv'
    if all_results:
        import csv
        with open(results_csv, 'w', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=['date', 'scanner', 'ticker', 'entry', 'exit', 'return_pct', 'days_ahead'])
            writer.writeheader()
            for r in all_results:
                writer.writerow(r)
        print(f'\\nResults written to {results_csv}')
        print(f'Total records: {len(all_results)}')
        # Summary
        surf_returns = [r['return_pct'] for r in all_results if r['scanner'] == 'surf']
        pull_returns = [r['return_pct'] for r in all_results if r['scanner'] == 'pullback']
        if surf_returns:
            avg_surf = sum(surf_returns)/len(surf_returns)
            print(f'Surf average 5-day forward return over {len(surf_returns)} signals: {avg_surf:.2f}%')
        if pull_returns:
            avg_pull = sum(pull_returns)/len(pull_returns)
            print(f'Pullback average 5-day forward return over {len(pull_returns)} signals: {avg_pull:.2f}%')
    else:
        print('No results to write.')

if __name__ == '__main__':
    main()