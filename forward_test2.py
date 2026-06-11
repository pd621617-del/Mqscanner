#!/usr/bin/env python3
"""
Forward test surf and pullback scanners using cached historical data and the TXT outputs we already generated.
We have dated cache files and dated TXT outputs in backtest_outputs/YYYYMMDD/.
For each date, we:
  1. Set cache to market_data_YYYYMMDD.db
  2. Read surf_YYYYMMDD.txt and pullback_YYYYMMDD.txt from backtest_outputs/YYYYMMDD/
  3. Extract tickers from those TXT files
  4. For each ticker, get entry price = close from cache (as of that date)
  5. Fetch forward data from yfinance from signal date to signal date + 20 calendar days
  6. Compute return over first 5 trading days (or available)
  7. Record results.
"""
import os
import sys
import shutil
import subprocess
import datetime
from pathlib import Path

# Use the venv python
VENV_PYTHON = '/home/hermes/projects/mq-scanner/.venv/bin/python'
PROJ = Path('/home/hermes/projects/mq-scanner')
CACHE_DIR = PROJ / 'cache'
DB_PATH = CACHE_DIR / 'market_data.db'
BACKUP_DB = CACHE_DIR / 'market_data.db.backup_current'
BACKTEST_ROOT = PROJ / 'backtest_outputs'  # where we have dated folders with TXT files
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

def extract_tickers_from_txt(txt_path):
    """Extract ticker symbols from scanner TXT file."""
    tickers = []
    if not txt_path.exists():
        return tickers
    with open(txt_path, 'r') as f:
        lines = f.readlines()
    in_data = False
    for line in lines:
        if line.startswith('----'):
            in_data = True
            continue
        if in_data and line.strip() == '':
            break
        if in_data:
            # line format: e.g., ' 1 AAL[S]     13.57 -2.58   13.95   13.43   3.7  1.05 100 Surf EMA9/21 surf20d MACD+'
            parts = line.split()
            if len(parts) >= 2:
                ticker = parts[1]
                # Remove any exchange flag like [S] or [S]
                base = ticker.split('[')[0]
                tickers.append(base)
    return tickers

def get_close_from_cache(ticker, date_str):
    """Get the close price for ticker from the cache (which is set to date_str)."""
    sys.path.insert(0, str(PROJ))
    from cache_reader import load_all_bars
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
    all_results = []
    for date_str in dates:
        print(f'\\n=== Processing date {date_str} ===')
        # Set cache to this date
        try:
            set_cache(date_str)
        except Exception as e:
            print(f'Failed to set cache: {e}')
            continue
        # Define paths to TXT files
        surf_txt = BACKTEST_ROOT / date_str / f'surf_{date_str}.txt'
        pullback_txt = BACKTEST_ROOT / date_str / f'pullback_{date_str}.txt'
        # If the files don't exist with that exact name, try to find any surf/txt file
        if not surf_txt.exists():
            # fallback: look for any surf_*.txt in the directory
            surf_candidates = list(BACKTEST_ROOT / date_str).glob('surf_*.txt')
            if surf_candidates:
                surf_txt = surf_candidates[0]
        if not pullback_txt.exists():
            pullback_candidates = list(BACKTEST_ROOT / date_str).glob('pullback_*.txt')
            if pullback_candidates:
                pullback_txt = pullback_candidates[0]
        print(f'  Surf TXT: {surf_txt.name if surf_txt.exists() else "MISSING"}')
        print(f'  Pullback TXT: {pullback_txt.name if pullback_txt.exists() else "MISSING"}')
        surf_tickers = extract_tickers_from_txt(surf_txt) if surf_txt.exists() else []
        pullback_tickers = extract_tickers_from_txt(pullback_txt) if pullback_txt.exists() else []
        print(f'  Surf tickers: {len(surf_tickers)}')
        print(f'  Pullback tickers: {len(pullback_tickers)}')
        # Limit to first 5 each for brevity
        for ticker in surf_tickers[:5]:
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
        # Restore cache after each date
        restore_cache()
    # Write results to CSV
    results_csv = RESULTS_DIR / 'forward_test_results.csv'
    if all_results:
        import csv
        with open(results_csv, 'w', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=['date', 'scanner', 'ticker', 'entry', 'start_price', 'end_price', 'return_pct', 'days_ahead'])
            writer.writeheader()
            for r in all_results:
                writer.writerow(r)
        print(f'\\nResults written to {results_csv}')
        print(f'Total records: {len(all_results)}')
        # Print summary
        surf_returns = [r['return_pct'] for r in all_results if r['scanner'] == 'surf']
        pull_returns = [r['return_pct'] for r in all_results if r['scanner'] == 'pullback']
        if surf_returns:
            avg_surf = sum(surf_returns)/len(surf_returns)
            print(f'Surf average return over {len(surf_returns)} signals: {avg_surf:.2f}%')
        if pull_returns:
            avg_pull = sum(pull_returns)/len(pull_returns)
            print(f'Pullback average return over {len(pull_returns)} signals: {avg_pull:.2f}%')
    else:
        print('No results to write.')

if __name__ == '__main__':
    main()