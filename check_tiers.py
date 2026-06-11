import sys
sys.path.insert(0, '/home/hermes/projects/mq-scanner')
from scanners import minervini as minervini_module
from cache_reader import load_all_bars, load_fundamentals_metadata
from minervini_universe import MinerviniUniverseFilter
from config import MIN_DOLLAR_VOL

# Load universe
all_data = load_all_bars()
metadata = load_fundamentals_metadata()
universe_filter = MinerviniUniverseFilter()
universe = universe_filter.filter(all_data)
print(f"Universe size: {len(universe)}")

# Run minervini scanner
cfg = minervini_module.MinerviniConfig()
results = minervini_module.scan(universe, metadata=metadata, cfg=cfg)
print(f"Number of results: {len(results)}")

# Count tiers
strict_count = sum(1 for r in results if r.tier == "Strict SEPA")
tech_count = sum(1 for r in results if r.tier == "Technical Watch")
print(f"Strict SEPA: {strict_count}")
print(f"Technical Watch: {tech_count}")

# Show first 10 of each
print("\n--- Strict SEPA (first 10) ---")
for i, r in enumerate([r for r in results if r.tier == "Strict SEPA"][:10], 1):
    print(f"{i:2} {r.ticker:6} {r.price:7.2f} {r.score:3} {r.tier} {r.notes}")

print("\n--- Technical Watch (first 10) ---")
for i, r in enumerate([r for r in results if r.tier == "Technical Watch"][:10], 1):
    print(f"{i:2} {r.ticker:6} {r.price:7.2f} {r.score:3} {r.tier} {r.notes}")

# Now, let's check the visible violations in the Strict SEPA only
print("\n--- Checking Strict SEPA for visible violations (ADR>=3, Stop%<=4, 52wH<=15) ---")
violations = []
for r in results:
    if r.tier == "Strict SEPA":
        if r.adr_pct < 3.0:
            violations.append((r.ticker, f"ADR={r.adr_pct} < 3.0"))
        if r.stop_distance_pct > 4.0:
            violations.append((r.ticker, f"Stop%={r.stop_distance_pct} > 4.0"))
        if r.pct_below_52w_high > 15.0:
            violations.append((r.ticker, f"52wH={r.pct_below_52w_high} > 15.0"))
print(f"Strict SEPA violations: {len(violations)}")
if violations:
    print("First few:")
    for v in violations[:5]:
        print(f"  {v[0]}: {v[1]}")

# Now, let's check the Technical Watch for its own limits (which are looser)
print("\n--- Checking Technical Watch for its limits (ADR>=3, Stop%<=10, 52wH<=40) ---")
violations_tw = []
for r in results:
    if r.tier == "Technical Watch":
        if r.adr_pct < 3.0:
            violations_tw.append((r.ticker, f"ADR={r.adr_pct} < 3.0"))
        if r.stop_distance_pct > 10.0:
            violations_tw.append((r.ticker, f"Stop%={r.stop_distance_pct} > 10.0"))
        if r.pct_below_52w_high > 40.0:
            violations_tw.append((r.ticker, f"52wH={r.pct_below_52w_high} > 40.0"))
print(f"Technical Watch violations: {len(violations_tw)}")
if violations_tw:
    print("First few:")
    for v in violations_tw[:5]:
        print(f"  {v[0]}: {v[1]}")