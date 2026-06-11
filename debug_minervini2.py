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
print("\nMinervini Config:")
print(f"  min_price: {cfg.min_price}")
print(f"  min_dollar_vol: {cfg.min_dollar_vol}")
print(f"  min_bars: {cfg.min_bars}")
print(f"  stop_distance_max_pct: {cfg.stop_distance_max_pct}")
print(f"  min_adr_pct: {cfg.min_adr_pct}")
print(f"  pct_above_52w_low_min: {cfg.pct_above_52w_low_min}")
print(f"  pct_below_52w_high_max: {cfg.pct_below_52w_high_max}")
print(f"  base_weeks_min: {cfg.base_weeks_min}")
print(f"  base_weeks_max: {cfg.base_weeks_max}")
print(f"  contractions_min: {cfg.contractions_min}")
print(f"  contractions_max: {cfg.contractions_max}")
print(f"  breakout_vol_ratio_min: {cfg.breakout_vol_ratio_min}")
print(f"  base_depth_max_pct: {cfg.base_depth_max_pct}")
print(f"  min_eps_growth_yoy: {cfg.min_eps_growth_yoy}")
print(f"  min_revenue_growth_yoy: {cfg.min_revenue_growth_yoy}")
print(f"  use_fundamentals: {cfg.use_fundamentals}")
print(f"  require_fundamentals: {cfg.require_fundamentals}")

# Run the scanner to get results
results = minervini_module.scan(universe, metadata=metadata, cfg=cfg)
print(f"\nTotal results: {len(results)}")

# Now, for each result, let's check the conditions for Strict SEPA
# We'll print the first 10 results with detailed breakdown
print("\n--- Detailed breakdown for first 10 results ---")
for i, r in enumerate(results[:10], 1):
    print(f"\n{i} {r.ticker}:")
    print(f"  Price: {r.price:.2f}")
    print(f"  SMA50: {r.sma50:.2f}, SMA150: {r.sma150:.2f}, SMA200: {r.sma200:.2f}")
    print(f"  Trend pass (strict): {r.trend_pass} (price > SMA50 > SMA150 > SMA200 and SMA200 rising)")
    print(f"  SMA200 rising: {r.sma200_rising}")
    print(f"  52w low: {r.pct_above_52w_low:.2f}% (min {cfg.pct_above_52w_low_min}%)")
    print(f"  52w high: {r.pct_below_52w_high:.2f}% (max {cfg.pct_below_52w_high_max}%)")
    print(f"  Stop distance: {r.stop_distance_pct:.2f}% (max {cfg.stop_distance_max_pct}%)")
    print(f"  ADR: {r.adr_pct:.2f}% (min {cfg.min_adr_pct}%)")
    print(f"  Dollar volume: {r.dollar_vol:,.0f} (min {cfg.min_dollar_vol:,.0f})")
    print(f"  Base weeks: {r.base_weeks} (min {cfg.base_weeks_min})")
    print(f"  Contractions: {r.contractions} (min {cfg.contractions_min})")
    print(f"  Breakout vol ratio: {r.breakout_vol_ratio:.2f} (min {cfg.breakout_vol_ratio_min})")
    print(f"  Base depth max: {r.base_depth_pct:.2f}% (max {cfg.base_depth_max_pct}%)")
    print(f"  Has fundamentals: {r.has_fundamentals}")
    if r.has_fundamentals:
        print(f"  EPS growth YoY: {r.eps_growth_yoy:.2f}% (min {cfg.min_eps_growth_yoy}%)")
        print(f"  Revenue growth YoY: {r.revenue_growth_yoy:.2f}% (min {cfg.min_revenue_growth_yoy}%)")
    print(f"  Tier: {r.tier}")
    print(f"  Score: {r.score}")

    # Now compute the conditions for Strict SEPA
    strict_trend = r.trend_pass
    trend_ok = strict_trend and (r.pct_above_52w_low >= cfg.pct_above_52w_low_min) and (r.pct_below_52w_high <= cfg.pct_below_52w_high_max) and (r.stop_distance_pct <= cfg.stop_distance_max_pct)
    vcp_ok = (r.base_weeks >= cfg.base_weeks_min) and (r.contractions >= cfg.contractions_min) and (r.breakout_vol_ratio >= cfg.breakout_vol_ratio_min)
    fund_ok = True
    if r.has_fundamentals and cfg.use_fundamentals:
        if r.eps_growth_yoy is not None and r.eps_growth_yoy < cfg.min_eps_growth_yoy:
            fund_ok = False
        if r.revenue_growth_yoy is not None and r.revenue_growth_yoy < cfg.min_revenue_growth_yoy:
            fund_ok = False
    strict_sepa = trend_ok and vcp_ok and fund_ok
    print(f"  -> Strict SEPA conditions:")
    print(f"     Trend OK: {trend_ok} (strict_trend={strict_trend}, 52w_low>={cfg.pct_above_52w_low_min}? {r.pct_above_52w_low >= cfg.pct_above_52w_low_min}, 52w_high<={cfg.pct_below_52w_high_max}? {r.pct_below_52w_high <= cfg.pct_below_52w_high_max}, stop_dist<={cfg.stop_distance_max_pct}? {r.stop_distance_pct <= cfg.stop_distance_max_pct})")
    print(f"     VCP OK: {vcp_ok} (base_weeks>={cfg.base_weeks_min}? {r.base_weeks >= cfg.base_weeks_min}, contractions>={cfg.contractions_min}? {r.contractions >= cfg.contractions_min}, breakout_vol>={cfg.breakout_vol_ratio_min}? {r.breakout_vol_ratio >= cfg.breakout_vol_ratio_min})")
    print(f"     Fund OK: {fund_ok} (has_fund={r.has_fundamentals}, use_fund={cfg.use_fundamentals}, EPS ok={r.eps_growth_yoy is None or r.eps_growth_yoy >= cfg.min_eps_growth_yoy if r.has_fundamentals and cfg.use_fundamentals else 'NA'}, Rev ok={r.revenue_growth_yoy is None or r.revenue_growth_yoy >= cfg.min_revenue_growth_yoy if r.has_fundamentals and cfg.use_fundamentals else 'NA'})")
    print(f"  -> Would be Strict SEPA: {strict_sepa} (currently tier is {r.tier})")

# Now, let's count how many would be Strict SEPA
strict_sepa_count = 0
for r in results:
    strict_trend = r.trend_pass
    trend_ok = strict_trend and (r.pct_above_52w_low >= cfg.pct_above_52w_low_min) and (r.pct_below_52w_high <= cfg.pct_below_52w_high_max) and (r.stop_distance_pct <= cfg.stop_distance_max_pct)
    vcp_ok = (r.base_weeks >= cfg.base_weeks_min) and (r.contractions >= cfg.contractions_min) and (r.breakout_vol_ratio >= cfg.breakout_vol_ratio_min)
    fund_ok = True
    if r.has_fundamentals and cfg.use_fundamentals:
        if r.eps_growth_yoy is not None and r.eps_growth_yoy < cfg.min_eps_growth_yoy:
            fund_ok = False
        if r.revenue_growth_yoy is not None and r.revenue_growth_yoy < cfg.min_revenue_growth_yoy:
            fund_ok = False
    if trend_ok and vcp_ok and fund_ok:
        strict_sepa_count += 1
print(f"\nNumber that would be Strict SEPA: {strict_sepa_count} out of {len(results)}")