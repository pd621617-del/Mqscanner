# Phased Run Plan for MQ‑Scanner

## Overview
Execute the full end‑to‑end MQ‑scanner workflow in discrete, documented phases. Each phase writes a markdown report (`PhaseN.md`) and produces artefacts under the desktop output folder `/mnt/c/Users/therock/Desktop/Scan outputs/`.

## Phase 0 – Environment sanity check
1. Verify Python version (`python3 --version`).
2. Confirm working directory is `/home/hermes/projects/mq-scanner`.
3. List required files:
   - `scan.py`
   - `universe_filter.py`
   - `cache/market_data.db`
4. Ensure output folder exists:
   ```bash
   mkdir -p "/mnt/c/Users/therock/Desktop/Scan outputs/"
   ```
5. Write `Phase0.md` with the above information.

## Phase 1 – Compile & static checks
1. Run `python3 -m compileall -q .` and capture exit code.
2. If exit ≠ 0 → write error to `Phase1.md` and abort.
3. If success → write `PASS` to `Phase1.md`.

## Phase 2 – Universe filter
1. Execute `python3 universe_filter.py` (script creates filtered CSVs in the project root).
2. Verify files exist:
   - `universe_filtered_YYYYMMDD.csv`
   - `universe_rejections_YYYYMMDD.csv`
3. Count rows in the filtered file (`wc -l`).
4. Record counts and any rejection summary in `Phase2.md`.
5. If filtered count < 10 → flag as *blindspot* (insufficient universe) and abort.

## Phase 3 – Cache freshness
1. Query SQLite for latest `as_of` timestamp:
   ```bash
   sqlite3 cache/market_data.db "SELECT MAX(as_of) FROM market_data;"
   ```
2. Compare to today’s date (UTC). If older than 23:30 UTC → schedule a cache refresh (`scripts/refresh.py`) **but do not run it now**; note in `Phase3.md` that data may be stale.
3. Write the timestamp and freshness flag to `Phase3.md`.

## Phase 4 – Run scanners (configurable mode)
Supported modes (passed to `scan.py`):
- `all` – full suite (surf, pullback, qull, minervini, SMA‑50, momentum)
- `surf` – EMA 9/21 surf only
- `pullback` – EMA 9/21 pullback
- `minervini` – Minervini SEPA
- `qull` – QULL‑watchlists (breakout, EP, parabolic)
- `sma50_trend` – SMA‑50 trend
- `overlap` – intersection of all enabled scanners

**Command template** (example runs all with diagnostics & CSV export):
```bash
python3 scan.py all \
    --export-csv \
    --write-diagnostics \
    --min-dollar-vol 5_000_000
```
1. Capture stdout/stderr.
2. Verify exit code 0.
3. Ensure a shortlist CSV (`shortlist_YYYYMMDD.csv`) appears in the output folder.
4. Count shortlist rows; must be ≤ 15. If > 15, note in `Phase4.md` that additional tightening is required.
5. Append a brief table of per‑scanner row counts (surf, pullback, etc.).

## Phase 5 – LLM review (Gemma 4 31B‑cloud)
1. Run the review script:
```bash
python3 llm_review.py --model "gemma4:31b-cloud" --input "shortlist_$(date +%Y%m%d).csv"
```
2. The script writes `review_YYYYMMDD.md` to the desktop folder.
3. Verify the file exists and is non‑empty. Record its path and size in `Phase5.md`.

## Phase 6 – Dashboard linkage & final verification
1. Ensure the dashboard JSON source points to the generated shortlist CSV (no copy). Update config file `dashboard_config.json` if needed:
```json
{"shortlist_path": "/mnt/c/Users/therock/Desktop/Scan outputs/shortlist_$(date +%Y%m%d).csv"}
```
2. Perform a quick health check by curling the dashboard endpoint (if local):
```bash
curl -s http://localhost:8000/health | grep OK
```
3. Write success/failure to `Phase6.md`.

## Consolidated Run Report
After all phases succeed, concatenate `Phase0.md` … `Phase6.md` into `RunReport_$(date +%Y%m%d).md` placed on the desktop.

## Blind‑spot checklist (review after plan generation)
- [ ] Output folder write permission (NTFS write via `write_text`).
- [ ] Universe CSV actually generated (some scripts silent on empty universe).
- [ ] Cache freshness – stale data may cause false rejections.
- [ ] Shortlist length > 15 – need tighter ADR/price thresholds.
- [ ] LLM review script may require internet; verify network access.
- [ ] Dashboard config path correctness (Linux‑style vs Windows‑style).
- [ ] Python dependencies (`pandas`, `numpy`, `tomli`) installed in the environment.
- [ ] No hard‑coded dollar‑vol threshold conflicting with user‑defined constant.

*End of plan.*