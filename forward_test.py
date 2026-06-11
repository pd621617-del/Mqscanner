#!/usr/bin/env python3
"""
Forward test surf and pullback scanners using cached historical data.
For each date in a list, we:
  1. Swap the cache with the dated cache (market_data_YYYYMMDD.db)
  2. Run scan.py surf --write-diagnostics and scan.py pullback --write-diagnostics
  3. Parse the resulting CSVs to get tickers and entry prices (using close from cache as entry)
  4. Use yfinance to fetch forward data from signal date to signal date + 10 calendar days
  5. Compute return over the first 5 trading days (or available period)
  6. Record results.
"""
import os
import sys
import shutil
import subprocess
import datetime
import csv
from pathlib import Path

# Use the venv python
VENV_PYTHON = '/home/hermes/projects/mq-scanner/.venv/bin/python'
PROJ = Path('/home/hermes/projects/mq-scanner')
CACHE_DIR = PROJ / 'cache'
DB_PATH = CACHE_DIR / 'market_data.db'
BACKUP_DB = CACHE_DIR / 'market_data.db.backup_current'
OUTPUT_DIR = Path('/mnt/c/Users/therock/Desktop/Scan outputs')
RESULTS_DIR = PROJ / 'forward_test_results'
RESULTS_DIR.mkdir(parents=True, exist_ok=True)

def backup_current_cache():
    if DB_PATH.exists():
        shutil.copy2(DB_PATH, BACKUP_DB)
        print(f'Backed up current cache to {BACKUP_DB}')
    else:
        print('No current cache to backup')

def restore_cache():
    if BACKUP_DB.exists():
        shutil.copy2(BACKUP_DB, DB_PATH)
        print(f'Restored cache from {BACKUP_DB}')
    else:
        print('No backup to restore')

def set_cache(date_str):
    """Replace market_data.db with the dated cache."""
    dated_db = CACHE_DIR / f'market_data_{date_str}.db'
    if not dated_db.exists():
        raise FileNotFoundError(f'Dated cache not found: {dated_db}')
    # Backup current first if not already backed up
    if not BACKUP_DB.exists():
        backup_current_cache()
    shutil.copy2(dated_db, DB_PATH)
    print(f'Set cache to {dated_db}')

def run_scan(mode):
    """Run scan.py for given mode with --write-diagnostics."""
    cmd = [VENV_PYTHON, str(PROJ / 'scan.py'), mode, '--write-diagnostics']
    print(f'Running: {" ".join(cmd)}')
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if result.returncode != 0:
        print(f'Error running scan {mode}: {result.stderr[:200]}')
        return False
    # Optionally print summary line
    for line in result.stdout.split('\\n'):
        if line.startswith('Done.'):
            print(f'  {line.strip()}')
            break
    return True

def parse_csv(csv_path):
    """Parse scanner CSV and return list of (ticker, entry_price)."""
    # We'll assume entry price is the close price from the cache, but we can also get from CSV if present.
    # The CSV columns vary by mode. We'll just read the ticker column and we'll get entry from cache later.
    tickers = []
    if not csv_path.exists():
        return tickers
    with open(csv_path, 'r') as f:
        reader = csv.DictReader(f)
        for row in reader:
            ticker = row.get('ticker') or row.get('Ticker')
            if ticker:
                # Remove any exchange suffix? Usually ticker is plain.
                tickers.append(ticker.strip())
    return tickers

def get_close_from_cache(ticker, date_str):
    """Get the close price for ticker from the cache (which is set to date_str)."""
    # We need to load the cache directly.
    sys.path.insert(0, str(PROJ))
    from cache_reader import load_all_bars
    # Temporarily set the DB_PATH? The load_all_bars uses the global DB_PATH.
    # Since we already swapped the cache file, we can just call load_all_bars.
    universe = load_all_bars()
    if ticker in universe:
        return universe[ticker].bars[-1].close
    else:
        return None

def fetch_forward_return(ticker, signal_date, days_ahead=5):
    """Fetch forward return using yfinance from signal_date to signal_date + days_ahead*?"""
    import yfinance as yf
    import pandas as pd
    # Convert signal_date string to datetime
    start_dt = datetime.datetime.strptime(signal_date, '%Y%m%d')
    # We'll fetch data from start_dt to start_dt + 20 calendar days to ensure enough trading days
    end_dt = start_dt + datetime.timedelta(days=20)
    start_str = start_dt.strftime('%Y-%m-%d')
    end_str = end_dt.strftime('%Y-%m-%d')
    try:
        data = yf.download(ticker, start=start_str, end=end_str, progress=False)
    except Exception as e:
        print(f'  yfinance download error for {ticker}: {e}')
        return None
    if data.empty:
        print(f'  No data downloaded for {ticker}')
        return None
    # Get the Close series
    if isinstance(data.columns, pd.MultiIndex):
        # If multi-index, we need to select the ticker column
        if ('Close', ticker) in data.columns:
            close_series = data[('Close', ticker)]
        else:
            # Try to get any column with Close level 0
            close_cols = [col for col in data.columns if col[0] == 'Close']
            if close_cols:
                close_series = data[close_cols[0]]
            else:
                print(f'  Could not find Close column for {ticker}')
                return None
    else:
        close_series = data['Close']
    close_series = close_series.dropna()
    if len(close_series) < 2:
        print(f'  Insufficient close data for {ticker}: {len(close_series)} points')
        return None
    # We want the close at the start date (should be first point if data includes start date)
    # However, yfinance may not include the start date if it's not a trading day? We'll use the first available.
    start_price = close_series.iloc[0]
    # We want the price after 5 trading days. We'll approximate by taking the 5th index (0-indexed) if available.
    if len(close_series) >= 6:
        end_price = close_series.iloc[5]  # 0: day0, 1: day1, ... 5: day5
        actual_days = 5
    else:
        # Use the last available
        end_price = close_series.iloc[-1]
        actual_days = len(close_series) - 1
    if actual_days <= 0:
        return None
    ret = (end_price - start_price) / start_price * 100
    return ret, actual_days, start_price, end_price

def main():
    # List of dates to test (from our backtest outputs)
    dates = ['20260527', '20260528', '20260529', '20260530', '20260531']
    # We'll also include today? Not needed.
    all_results = []
    for date_str in dates:
        print(f'\\n=== Processing date {date_str} ===')
        # Set cache to this date
        try:
            set_cache(date_str)
        except Exception as e:
            print(f'Failed to set cache: {e}')
            continue
        # Run surf scan
        print('  Running surf scanner...')
        if not run_scan('surf'):
            continue
        # Run pullback scan
        print('  Running pullback scanner...')
        if not run_scan('pullback'):
            continue
        # Parse output CSVs
        surf_csv = OUTPUT_DIR / f'surf_{date_str}.csv'
        pullback_csv = OUTPUT_DIR / f'pullback_{date_str}.csv'
        surf_tickers = parse_csv(surf_csv)
        pullback_tickers = parse_csv(pullback_csv)
        print(f'  Surf tickers: {len(surf_tickers)}')
        print(f'  Pullback tickers: {len(pullback_tickers)}')
        # For each ticker, get entry price from cache and compute forward return
        for ticker in surf_tickers[:5]:  # limit to first 5 for brevity
            entry = get_close_from_cache(ticker, date_str)
            if entry is None:
                print(f'    {ticker}: not in cache')
                continue
            forward = fetch_forward_return(ticker, date_str, days_ahead=5)
            if forward is None:
                print(f'    {ticker}: forward return failed')
                continue
            ret, days, start_p, end_p = forward
            all_results.append({
                'date': date_str,
                'scanner': 'surf',
                'ticker': ticker,
                'entry': entry,
                'start_price': start_p,
                'end_price': end_p,
                'return_pct': ret,
                'days_ahead': days
            })
            print(f'    {ticker}: entry={entry:.2f}, {days}d later={end_p:.2f}, return={ret:.2f}%')
        for ticker in pullback_tickers[:5]:
            entry = get_close_from_cache(ticker, date_str)
            if entry is None:
                print(f'    {ticker}: not in cache')
                continue
            forward = fetch_forward_return(ticker, date_str, days_ahead=5)
            if forward is None:
                print(f'    {ticker}: forward return failed')
                continue
            ret, days, start_p, end_p = forward
            all_results.append({
                'date': date_str,
                'scanner': 'pullback',
                'ticker': ticker,
                'entry': entry,
                'start_price': start_p,
                'end_price': end_p,
                'return_pct': ret,
                'days_ahead': days
            })
            print(f'    {ticker}: entry={entry:.2f}, {days}d later={end_p:.2f}, return={ret:.2f}%')
        # Restore cache after each date? Actually we will keep the dated cache for next iteration? 
        # We'll restore to the original backup after each date to avoid confusion.
        restore_cache()
    # Write results to CSV
    results_csv = RESULTS_DIR / 'forward_test_results.csv'
    if all_results:
        with open(results_csv, 'w', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=['date', 'scanner', 'ticker', 'entry', 'start_price', 'end_price', 'return_pct', 'days_ahead'])
            writer.writeheader()
            for r in all_results:
                writer.writerow(r)
        print(f'\\nResults written to {results_csv}')
        print(f'Total records: {len(all_results)}')
    else:
        print('No results to write.')

if __name__ == '__main__':
    main()