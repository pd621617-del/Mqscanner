#!/usr/bin/env python3
"""
Forward test for today's surf and pullback signals using yfinance.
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

# Load cache to get today's close for each ticker (as of 2026-06-04)
universe = load_all_bars()
today_close = {}
for sym, data in universe.items():
    if data.bars:
        today_close[sym] = data.bars[-1].close

# Function to get forward return using yfinance via subprocess
def get_forward_return(ticker):
    venv_py = '/home/hermes/projects/mq-scanner/.venv/bin/python'
    code = '''
import sys
import yfinance as yf
import datetime
ticker = sys.argv[1]
# Get data for the next 10 calendar days to cover up to 5 trading days
today = datetime.date.today()
start = today.strftime("%Y-%m-%d")
end = (today + datetime.timedelta(days=10)).strftime("%Y-%m-%d")
data = yf.download(ticker, start=start, end=end, progress=False)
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
    result = subprocess.run([venv_py, '-c', code, ticker], capture_output=True, text=True)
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

print("\n=== Surf Forward Returns (5-day) ===")
surf_returns = []
for ticker in surf_tickers[:10]:
    if ticker not in today_close:
        print(f"{ticker}: not in cache")
        continue
    entry = today_close[ticker]
    forward = get_forward_return(ticker)
    if forward is None:
        print(f"{ticker}: forward data failed")
        continue
    start_price, end_price, ret, days_ahead = forward
    # Use entry as start price for consistency (should match start_price)
    ret_using_entry = (end_price - entry) / entry * 100
    surf_returns.append(ret_using_entry)
    print(f"{ticker:6} entry={entry:8.2f} {days_ahead}d later={end_price:8.2f} return={ret_using_entry:7.2f}%")

print("\n=== Pullback Forward Returns (5-day) ===")
pull_returns = []
for ticker in pullback_tickers[:10]:
    if ticker not in today_close:
        print(f"{ticker}: not in cache")
        continue
    entry = today_close[ticker]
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