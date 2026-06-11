#!/usr/bin/env python3
"""
Forward test for today's surf and pullback signals using the cache date as signal date.
"""
import sys, os, subprocess, datetime
sys.path.insert(0, '/home/hermes/projects/mq-scanner')
from cache_reader import load_all_bars

surf_txt = '/mnt/c/Users/therock/Desktop/Scan outputs/surf_20260604.txt'
pullback_txt = '/mnt/c/Users/therock/Desktop/Scan outputs/pullback_20260604.txt'

def extract_tickers_from_surf(path):
    tickers = []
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

def extract_tickers_from_pullback(path):
    tickers = []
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

surf_tickers = extract_tickers_from_surf(surf_txt)
pullback_tickers = extract_tickers_from_pullback(pullback_txt)

print(f'Surf tickers: {len(surf_tickers)}')
print(f'Pullback tickers: {len(pullback_tickers)}')

# Load cache to get the date of the last bar (signal date) and close prices
universe = load_all_bars()
# Get the date from any symbol's last bar
signal_date = None
for sym, data in universe.items():
    if data.bars:
        signal_date = data.bars[-1].date
        break
if signal_date is None:
    print('Could not determine signal date from cache')
    sys.exit(1)
print(f'Signal date (cache last date): {signal_date}')

# Build map of ticker -> close price as of signal date
close_as_of = {}
for sym, data in universe.items():
    if data.bars:
        close_as_of[sym] = data.bars[-1].close

# Function to get forward return using yfinance from signal_date to signal_date + 10 calendar days
def get_forward_return(ticker):
    venv_py = '/home/hermes/projects/mq-scanner/.venv/bin/python'
    code = '''
import sys
import yfinance as yf
import datetime
ticker = sys.argv[1]
signal_date_str = sys.argv[2]  # YYYYMMDD
# Convert signal_date to datetime
signal_dt = datetime.datetime.strptime(signal_date_str, '%Y%m%d')
# Get data for the next 20 calendar days to ensure enough trading days
start_dt = signal_dt
end_dt = signal_dt + datetime.timedelta(days=20)
start_str = start_dt.strftime('%Y-%m-%d')
end_str = end_dt.strftime('%Y-%m-%d')
data = yf.download(ticker, start=start_str, end=end_str, progress=False)
if data.empty:
    print("NO_DATA")
else:
    close_series = data['Close'].dropna()
    if len(close_series) < 2:
        print("INSUFFICIENT_DATA")
    else:
        start_price = close_series.iloc[0]
        if len(close_series) >= 6:
            end_price = close_series.iloc[5]
            days_ahead = 5
        else:
            end_price = close_series.iloc[-1]
            days_ahead = len(close_series) - 1
        ret = (end_price - start_price) / start_price * 100
        print(f"{start_price:.2f},{end_price:.2f},{ret:.2f},{days_ahead}")
'''
    result = subprocess.run([venv_py, '-c', code, ticker, signal_date.strftime('%Y%m%d')], capture_output=True, text=True)
    if result.returncode != 0:
        # print(f"Error: {result.stderr}")
        return None
    output = result.stdout.strip()
    if output == "NO_DATA":
        return None
    if output == "INSUFFICIENT_DATA":
        return None
    parts = output.split(',')
    if len(parts) != 4:
        # print(f"Unexpected output: {output}")
        return None
    try:
        start_price = float(parts[0])
        end_price = float(parts[1])
        ret = float(parts[2])
        days_ahead = int(parts[3])
        return start_price, end_price, ret, days_ahead
    except ValueError:
        # print(f"Could not parse: {output}")
        return None

print("\n=== Surf Forward Returns (5-day from signal date) ===")
surf_returns = []
for ticker in surf_tickers[:10]:
    if ticker not in close_as_of:
        print(f"{ticker}: not in cache")
        continue
    entry = close_as_of[ticker]
    forward = get_forward_return(ticker)
    if forward is None:
        print(f"{ticker}: forward data failed")
        continue
    start_price, end_price, ret, days_ahead = forward
    # Use entry as start price for consistency (should match start_price)
    ret_using_entry = (end_price - entry) / entry * 100
    surf_returns.append(ret_using_entry)
    print(f"{ticker:6} entry={entry:8.2f} {days_ahead}d later={end_price:8.2f} return={ret_using_entry:7.2f}%")

print("\n=== Pullback Forward Returns (5-day from signal date) ===")
pull_returns = []
for ticker in pullback_tickers[:10]:
    if ticker not in close_as_of:
        print(f"{ticker}: not in cache")
        continue
    entry = close_as_of[ticker]
    forward = get_forward_return(ticker)
    if forward is None:
        print(f"{ticker}: forward data failed")
        continue
    start_price, end_price, ret, days_ahead = forward
    ret_using_entry = (end_price - entry) / entry * 100
    pull_returns.append(ret_using_entry)
    print(f"{ticker:6} entry={entry:8.2f} {days_ahead}d later={end_price:8.2f} return={ret_using_entry:7.2f}%")

if surf_returns:
    avg_surf = sum(surf_returns)/len(surf_returns)
    print(f"\nSurf average forward return over {len(surf_returns)} signals: {avg_surf:.2f}%")
if pull_returns:
    avg_pull = sum(pull_returns)/len(pull_returns)
    print(f"Pullback average forward return over {len(pull_returns)} signals: {avg_pull:.2f}%")