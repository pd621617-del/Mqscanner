# Phase6.md (updated)

- Dashboard config should point to the **LLM‑ranked shortlist**:
  ```json
  {"shortlist_path": "/mnt/c/Users/therock/Desktop/Scan outputs/llm_ranked_watchlist_20260610.csv"}
  ```
- Verify file exists:
  ```bash
  test -r "/mnt/c/Users/therock/Desktop/Scan outputs/llm_ranked_watchlist_20260610.csv" && echo OK
  ```
- Health‑check the dashboard (if running locally):
  ```bash
  curl -s http://localhost:8000/health | grep OK
  ```
- No further actions taken. Adjust filters or rerun a subset of scanners to bring the shortlist under 15 rows if required.
