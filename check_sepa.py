import sys
import os
sys.path.insert(0, '/home/hermes/projects/mq-scanner')
from cache_reader import load_fundamentals_metadata
import re

def parse_fund_note(note):
    eps = None
    rev = None
    if not note:
        return eps, rev
    eps_match = re.search(r'E(\d+)', note)
    if eps_match:
        eps = int(eps_match.group(1))
    rev_match = re.search(r'R(\d+)', note)
    if rev_match:
        rev = int(rev_match.group(1))
    return eps, rev

def fundamentals_pass(ticker, metadata):
    data = metadata.get(ticker, {})
    eps_raw = data.get('eps_growth_yoy') or data.get('epsGrowthYoy')
    rev_raw = data.get('revenue_growth_yoy') or data.get('revenueGrowthYoy')
    has_fund = bool(data)
    if not has_fund:
        return True
    eps_ok = True
    rev_ok = True
    if eps_raw is not None:
        eps_pct = float(eps_raw) * 100
        if eps_pct < 20.0:
            eps_ok = False
    if rev_raw is not None:
        rev_pct = float(rev_raw) * 100
        if rev_pct < 15.0:
            rev_ok = False
    return eps_ok and rev_ok

def main():
    metadata = load_fundamentals_metadata()
    file_path = "/mnt/c/Users/therock/Desktop/Scan outputs/sepa_20260607.txt"
    with open(file_path, 'r') as f:
        lines = f.readlines()
    data_lines = lines[4:]  # skip header
    parsed = []
    for i, line in enumerate(data_lines, start=5):
        line = line.rstrip('\n')
        if not line.strip():
            continue
        parts = line.split()
        if len(parts) < 8:
            continue
        try:
            rank = int(parts[0])
            ticker = parts[1]
            price = float(parts[2])
            entry = float(parts[3])
            adr = float(parts[4])
            stop_pct = float(parts[5])
            _52wH = float(parts[6])
            if len(parts) == 9:
                fund_note = parts[7]
                score = int(parts[8])
            elif len(parts) == 8:
                fund_note = ''
                score = int(parts[7])
            else:
                continue
        except ValueError:
            continue
        parsed.append((rank, ticker, price, entry, adr, stop_pct, _52wH, fund_note, score))

    print(f"Total parsed lines: {len(parsed)}")
    # Visible violations
    violations = []
    for rank, ticker, price, entry, adr, stop_pct, _52wH, fund_note, score in parsed:
        if adr < 3.0:
            violations.append((rank, ticker, f"ADR={adr} < 3.0"))
        if stop_pct > 4.0:
            violations.append((rank, ticker, f"Stop%={stop_pct} > 4.0"))
        if _52wH > 15.0:
            violations.append((rank, ticker, f"52wH={_52wH} > 15.0"))
    print(f"Visible violations (ADR, Stop%, 52wH): {len(violations)}")
    if violations:
        print("First few violations:")
        for v in violations[:5]:
            print(f"  Rank {v[0]} ({v[1]}): {v[2]}")

    # Fundamental check
    fund_pass = []
    fund_fail = []
    for rank, ticker, price, entry, adr, stop_pct, _52wH, fund_note, score in parsed:
        if fundamentals_pass(ticker, metadata):
            fund_pass.append((rank, ticker, score, fund_note))
        else:
            fund_fail.append((rank, ticker, score, fund_note))
    print(f"\nFundamental pass: {len(fund_pass)}, fail: {len(fund_fail)}")

    # Show some fundamentals fails with their scores and notes
    if fund_fail:
        print("\nExamples of fundamental fails:")
        for rank, ticker, score, note in fund_fail[:10]:
            print(f"  Rank {rank} {ticker}: score {score}, note '{note}'")
        # Also show the distribution of scores for fails
        scores = [s for _, _, s, _ in fund_fail]
        print(f"  Score range: {min(scores)} - {max(scores)}, avg {sum(scores)/len(scores):.1f}")

    # Show some fundamentals passes
    if fund_pass:
        print("\nExamples of fundamental passes:")
        for rank, ticker, score, note in fund_pass[:10]:
            print(f"  Rank {rank} {ticker}: score {score}, note '{note}'")

    # Now, let's check the actual metadata for the first few to see if the note matches
    print("\n--- Checking note vs actual for first 10 ---")
    for rank, ticker, price, entry, adr, stop_pct, _52wH, fund_note, score in parsed[:10]:
        data = metadata.get(ticker, {})
        eps_raw = data.get('eps_growth_yoy') or data.get('epsGrowthYoy')
        rev_raw = data.get('revenue_growth_yoy') or data.get('revenueGrowthYoy')
        eps_pct = None if eps_raw is None else float(eps_raw) * 100
        rev_pct = None if rev_raw is None else float(rev_raw) * 100
        eps_note, rev_note = parse_fund_note(fund_note)
        print(f"{ticker}: EPS raw={eps_raw} -> {eps_pct:.1f}% if not None, Rev raw={rev_raw} -> {rev_pct:.2f}% if not None")
        print(f"  Fund note: '{fund_note}' -> EPS note: {eps_note}, Rev note: {rev_note}")
        if eps_pct is not None and eps_pct > 0:
            expected = int(round(eps_pct))
            if eps_note != expected:
                print(f"    EPS note mismatch: note={eps_note}, expected={expected}")
        if rev_pct is not None and rev_pct > 0:
            expected = int(round(rev_pct))
            if rev_note != expected:
                print(f"    Rev note mismatch: note={rev_note}, expected={expected}")

if __name__ == '__main__':
    main()