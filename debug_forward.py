#!/usr/bin/env python3
"""
Debug forward returns for a few signals using dated caches.
"""
import sys, os
sys.path.insert(0, '/home/hermes/projects/mq-scanner')
from cache_reader import load_all_bars
from pathlib import Path

PROJ = Path('/home/hermes/projects/mq-scanner')
CACHE_DIR = PROJ / 'cache'

def load_universe(date_str):
    dated_db = CACHE_DIR / f'market_data_{date_str}.db'
    if not dated_db.exists():
        return None
    # Temporarily swap
    backup = CACHE_DIR / 'market_data.db.backup_tmp'
    import shutil
    shutil.copy2(CACHE_DIR / 'market_data.db', backup)
    shutil.copy2(dated_db, CACHE_DIR / 'market_data.db')
    try:
        universe = load_all_bars()
        return universe
    finally:
        shutil.copy2(backup, CACHE_DIR / 'market_data.db')
        backup.unlink(missing_ok=True)

# Test with date 20260527 and target 20260601 (5 days later)
date_str = '20260527'
target_str = '20260601'
print(f'Loading cache for {date_str} and {target_str}')
uni1 = load_universe(date_str)
uni2 = load_universe(target_str)
if uni1 is None or uni2 is None:
    print('Failed to load universes')
    sys.exit(1)

close1 = {sym: data.bars[-1].close for sym, data in uni1.items() if data.bars}
close2 = {sym: data.bars[-1].close for sym, data in uni2.items() if data.bars}
print(f'Number of symbols in {date_str}: {len(close1)}')
print(f'Number of symbols in {target_str}: {len(close2)}')

# Find intersection
common = set(close1.keys()) & set(close2.keys())
print(f'Common symbols: {len(common)}')
if len(common) == 0:
    print('No common symbols')
    sys.exit(1)

# Pick a few symbols to inspect
for sym in list(common)[:5]:
    c1 = close1[sym]
    c2 = close2[sym]
    ret = (c2 - c1) / c1 * 100
    print(f'{sym}: {date_str} close={c1:.2f}, {target_str} close={c2:.2f}, return={ret:.2f}%')

# Now let's see if we can get scanner signals for date_str
# We have backtest outputs for surf and pullback
backtest_root = Path('/home/hermes/projects/mq-scanner/backtest_outputs')
date_folder = backtest_root / date_str
if not date_folder.exists():
    print(f'Backtest folder not found: {date_folder}')
else:
    surf_txt = None
    for f in date_folder.glob('surf_*.txt'):
        surf_txt = f
        break
    pullback_txt = None
    for f in date_folder.glob('pullback_*.txt'):
        pullback_txt = f
        break
    if surf_txt:
        print(f'Surf file: {surf_txt.name}')
        # parse tickers
        with open(surf_txt, 'r') as f:
            lines = f.readlines()
        in_data = False
        tickers = []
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
        print(f'  Found {len(tickers)} surf tickers')
        # For each ticker, compute return using our close maps
        for ticker in tickers[:5]:
            if ticker in close1 and ticker in close2:
                c1 = close1[ticker]
                c2 = close2[ticker]
                ret = (c2 - c1) / c1 * 100
                print(f'    {ticker}: {c1:.2f} -> {c2:.2f} = {ret:.2f}%')
            else:
                print(f'    {ticker}: missing in one of the caches')
    if pullback_txt:
        print(f'Pullback file: {pullback_txt.name}')
        with open(pullback_txt, 'r') as f:
            lines = f.readlines()
        in_data = False
        tickers = []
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
        print(f'  Found {len(tickers)} pullback tickers')
        for ticker in tickers[:5]:
            if ticker in close1 and ticker in close2:
                c1 = close1[ticker]
                c2 = close2[ticker]
                ret = (c2 - c1) / c1 * 100
                print(f'    {ticker}: {c1:.2f} -> {c2:.2f} = {ret:.2f}%')
            else:
                print(f'    {ticker}: missing in one of the caches')