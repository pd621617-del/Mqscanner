import sys
sys.path.insert(0, '/home/hermes/projects/mq-scanner')
from scanners import minervini as minervini_module
from cache_reader import load_all_bars, load_fundamentals_metadata
from minervini_universe import MinerviniUniverseFilter

# Load data
all_data = load_all_bars()
metadata = load_fundamentals_metadata()
universe_filter = MinerviniUniverseFilter()
universe = universe_filter.filter(all_data)
print(f"Universe size: {len(universe)}")

# Use the same config as in the scanner (after our patches)
cfg = minervini_module.MinerviniConfig()
# Run the scanner to get results
results = minervini_module.scan(universe, metadata=metadata, cfg=cfg)
print(f"Total results: {len(results)}")

# Now, for each result, check if it would be Strict SEPA under the current config
# We'll recompute the conditions to see which fail.
strict_sepa_count = 0
fail_reasons = {}
for r in results:
    # We have the result object with many fields.
    # We need to recompute the strict SEPA conditions using the same logic as in the scanner.
    # But we can use the fields we have: trend_pass (strict_trend), sma200_rising, etc.
    # However, note that the trend_pass in the result is strict_trend (price > sma50 > sma150 > sma200 and sma200_rising).
    # We also have the other conditions: pct_above_52w_low, pct_below_52w_high, stop_distance_pct.
    # And we have the VCP-related fields: base_weeks, contractions, breakout_vol_ratio.
    # And fundamental: has_fundamentals, eps_growth_yoy, revenue_growth_yoy.
    # We'll use the config thresholds.
    
    # 1. Trend template (strict) -> we have r.trend_pass (which is strict_trend)
    strict_trend = r.trend_pass
    # 2. 52w low
    pct_above_low = r.pct_above_52w_low
    # 3. 52w high
    pct_below_high = r.pct_below_52w_high
    # 4. Stop distance
    stop_dist = r.stop_distance_pct
    # 5. VCP pass
    base_weeks = r.base_weeks
    contractions = r.contractions
    breakout_vol_ratio = r.breakout_vol_ratio
    # 6. Fundamental pass
    has_fund = r.has_fundamentals
    eps_growth = r.eps_growth_yoy
    rev_growth = r.revenue_growth_yoy
    
    # Apply thresholds from config
    trend_ok = strict_trend and (pct_above_low >= cfg.pct_above_52w_low_min) and (pct_below_high <= cfg.pct_below_52w_high_max) and (stop_dist <= cfg.stop_distance_max_pct)
    vcp_ok = (base_weeks >= cfg.base_weeks_min) and (contractions >= cfg.contractions_min) and (breakout_vol_ratio >= cfg.breakout_vol_ratio_min)
    fund_ok = True
    if has_fund and cfg.use_fundamentals:
        if eps_growth is not None and eps_growth < cfg.min_eps_growth_yoy:
            fund_ok = False
        if rev_growth is not None and rev_growth < cfg.min_revenue_growth_yoy:
            fund_ok = False
    # If not has_fund or not use_fundamentals, fund_ok remains True.
    
    strict_sepa = trend_ok and vcp_ok and fund_ok
    if strict_sepa:
        strict_sepa_count += 1
    else:
        # Collect reasons
        if not strict_trend:
            fail_reasons.setdefault('strict_trend', 0)
            fail_reasons['strict_trend'] += 1
        if not (pct_above_low >= cfg.pct_above_52w_low_min):
            fail_reasons.setdefault('pct_above_low', 0)
            fail_reasons['pct_above_low'] += 1
        if not (pct_below_high <= cfg.pct_below_52w_high_max):
            fail_reasons.setdefault('pct_below_high', 0)
            fail_reasons['pct_below_high'] += 1
        if not (stop_dist <= cfg.stop_distance_max_pct):
            fail_reasons.setdefault('stop_dist', 0)
            fail_reasons['stop_dist'] += 1
        if not vcp_ok:
            fail_reasons.setdefault('vcp_ok', 0)
            fail_reasons['vcp_ok'] += 1
        if not fund_ok:
            fail_reasons.setdefault('fund_ok', 0)
            fail_reasons['fund_ok'] += 1

print(f"\nNumber that would be Strict SEPA: {strict_sepa_count}")
print("Failure counts:")
for reason, count in fail_reasons.items():
    print(f"  {reason}: {count}")

# Let's also show a few examples of each failure type
print("\n--- Examples of each failure type (first 5 each) ---")
examples = {reason: [] for reason in fail_reasons}
for r in results:
    # Recompute as above
    strict_trend = r.trend_pass
    pct_above_low = r.pct_above_52w_low
    pct_below_high = r.pct_below_52w_high
    stop_dist = r.stop_distance_pct
    base_weeks = r.base_weeks
    contractions = r.contractions
    breakout_vol_ratio = r.breakout_vol_ratio
    has_fund = r.has_fundamentals
    eps_growth = r.eps_growth_yoy
    rev_growth = r.revenue_growth_yoy
    
    trend_ok = strict_trend and (pct_above_low >= cfg.pct_above_52w_low_min) and (pct_below_high <= cfg.pct_below_52w_high_max) and (stop_dist <= cfg.stop_distance_max_pct)
    vcp_ok = (base_weeks >= cfg.base_weeks_min) and (contractions >= cfg.contractions_min) and (breakout_vol_ratio >= cfg.breakout_vol_ratio_min)
    fund_ok = True
    if has_fund and cfg.use_fundamentals:
        if eps_growth is not None and eps_growth < cfg.min_eps_growth_yoy:
            fund_ok = False
        if rev_growth is not None and rev_growth < cfg.min_revenue_growth_yoy:
            fund_ok = False
    
    if not strict_trend and len(examples['strict_trend']) < 5:
        examples['strict_trend'].append((r.ticker, r.price, r.trend_pass, r.pct_above_52w_low, r.pct_below_52w_high, r.stop_distance_pct))
    if not (pct_above_low >= cfg.pct_above_52w_low_min) and len(examples['pct_above_low']) < 5:
        examples['pct_above_low'].append((r.ticker, r.pct_above_low, r.pct_above_52w_low_min))
    if not (pct_below_high <= cfg.pct_below_52w_high_max) and len(examples['pct_below_high']) < 5:
        examples['pct_below_high'].append((r.ticker, r.pct_below_high, r.pct_below_52w_high_max))
    if not (stop_dist <= cfg.stop_distance_max_pct) and len(examples['stop_dist']) < 5:
        examples['stop_dist'].append((r.ticker, r.stop_distance_pct, r.stop_distance_max_pct))
    if not vcp_ok and len(examples['vcp_ok']) < 5:
        examples['vcp_ok'].append((r.ticker, r.base_weeks, r.contractions, r.breakout_vol_ratio))
    if not fund_ok and len(examples['fund_ok']) < 5:
        examples['fund_ok'].append((r.ticker, r.has_fundamentals, r.eps_growth_yoy, r.revenue_growth_yoy))

for reason, lst in examples.items():
    if lst:
        print(f"\n{reason}:")
        for ex in lst:
            print(f"  {ex}")
