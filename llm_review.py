#!/usr/bin/env python3
"""Lightweight LLM review layer for scanner outputs.

Reads compact CSV outputs from the scanner pipeline, selects the top 40
candidates, asks OpenRouter to grade each one, and writes a ranked
watchlist.

Usage:
    python3 llm_review.py                   # today, max 40
    python3 llm_review.py --date 20260604   # specific date
    python3 llm_review.py --max 20          # fewer candidates
    python3 llm_review.py --model <model>   # override model
"""
from __future__ import annotations

import argparse
import csv
import os
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

from llm_client import call
from review_prompt import SYSTEM_PROMPT

# ── Paths ────────────────────────────────────────────────────────────────
PROJECT = Path(__file__).parent
OUTPUT = Path("/mnt/c/Users/therock/Desktop/Scan outputs")

# ── Scanner priority (lower = higher priority) ───────────────────────────
SCANNER_PRIORITY = {
    "Pullback": 0,
    "Surf": 1,
    "Qullamaggie Breakout": 2,
    "Qullamaggie EP": 3,
    "SEPA": 4,
    "Qullamaggie Parabolic": 5,
}

SCANNER_CSV_MAP = {
    "Pullback": "pullback",
    "Surf": "surf",
    "Qullamaggie Breakout": "qullamaggie",
    "Qullamaggie EP": "qullamaggie",
    "SEPA": "sepa",
    "Qullamaggie Parabolic": "qullamaggie",
}

# ── Strict token controls ────────────────────────────────────────────────
MAX_TOTAL = 40
MAX_PER_SCANNER = 10

# ── Helpers ──────────────────────────────────────────────────────────────

def _load_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        return list(reader)


def _build_queue(today: str) -> list[dict]:
    """Build review queue from scanner CSVs (or diagnostics CSV if present)."""
    # Try diagnostics queue first
    diag = OUTPUT / f"llm_review_queue_{today}.csv"
    if diag.exists():
        return _load_csv(diag)

    # Otherwise, build from individual scanner CSVs
    rows: list[dict] = []
    for scanner, base in SCANNER_CSV_MAP.items():
        csv_path = OUTPUT / f"{base}_{today}.csv"
        if csv_path.exists():
            for r in _load_csv(csv_path):
                r.setdefault("source", scanner)
                rows.append(r)
    return rows


def _limit_queue(rows: list[dict], max_total: int = MAX_TOTAL) -> list[dict]:
    """Apply strict token controls: max 10 per scanner, overall priority."""
    # Group by source/scanner
    groups: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        src = r.get("source", r.get("scanner", "Unknown"))
        groups[src].append(r)

    # Sort each group by score descending
    for grp in groups.values():
        grp.sort(key=lambda x: float(x.get("score", 0) or 0), reverse=True)

    # Pick up to MAX_PER_SCANNER from each group, respecting priority order
    selected: list[dict] = []
    priority_keys = sorted(groups.keys(), key=lambda s: SCANNER_PRIORITY.get(s, 99))
    for key in priority_keys:
        take = groups[key][:MAX_PER_SCANNER]
        if selected:
            remaining = max_total - len(selected)
            if remaining <= 0:
                break
            take = take[:remaining]
        selected.extend(take)
        if len(selected) >= max_total:
            break

    return selected


def _format_input(rows: list[dict]) -> str:
    """Format candidate data for the LLM."""
    lines: list[str] = []
    for i, r in enumerate(rows, 1):
        parts = [f"--- Candidate {i} ---"]
        parts.append(f"ticker: {r.get('ticker', 'N/A')}")
        parts.append(f"source: {r.get('source', r.get('scanner', 'N/A'))}")
        parts.append(f"setup: {r.get('setup', r.get('setup_type', 'N/A'))}")
        parts.append(f"price: {r.get('price', 'N/A')}")
        parts.append(f"score: {r.get('score', 'N/A')}")
        parts.append(f"pct_change: {r.get('pct_change', 'N/A')}")
        parts.append(f"rel_vol: {r.get('rel_vol', 'N/A')}")
        parts.append(f"dollar_vol: {r.get('dollar_vol', 'N/A')}")
        parts.append(f"adr_pct: {r.get('adr_pct', 'N/A')}")

        # Pullback-specific fields
        for fld in [
            "estimated_stop_pct", "support_cluster_count", "dist_ema9_pct",
            "dist_ema21_pct", "dist_sma50_pct", "dist_avwap_pct",
            "dist_prior_swing_pct", "range_10_pct", "range_20_pct",
        ]:
            val = r.get(fld)
            if val:
                parts.append(f"{fld}: {val}")

        # Risk / RS / earnings context for Nematron assessment
        for fld in [
            "rs_rank", "stop_distance_pct", "earnings_flag", "days_to_earnings",
            "weekly_trend_pass", "entry_price", "suggested_shares", "suggested_exposure",
        ]:
            val = r.get(fld)
            if val not in (None, "", "0", 0):
                parts.append(f"{fld}: {val}")

        parts.append(f"notes: {r.get('notes', '')}")
        lines.append("\n".join(parts))
    return "\n\n".join(lines)


def _parse_output(text: str) -> list[dict]:
    """Parse LLM response into structured rows. Handles markdown tables."""
    rows: list[dict] = []
    cols = [
        "ticker", "grade", "scanner", "setup_type",
        "one_line_reason", "main_risk",
        "invalidation_level_or_condition", "what_to_watch_next",
    ]

    for line in text.splitlines():
        line = line.strip()
        # Skip markdown separators and headers
        if not line or line.startswith("|---") or line.startswith("| ticker") or line.startswith("| Ticker"):
            continue

        # Handle markdown tables: strip leading/trailing pipes
        if line.startswith("|"):
            line = line.lstrip("|").rstrip("|")

        parts = [p.strip() for p in line.split("|")]
        # Filter out empty parts
        parts = [p for p in parts if p]

        if len(parts) >= 2:
            row = dict(zip(cols, parts + [""] * (len(cols) - len(parts))))
            if row.get("ticker") and row.get("grade"):
                rows.append(row)

    return rows


def _grade_sort_key(row: dict) -> tuple:
    """Sort by grade order, then scanner priority, then score desc."""
    grade_order = {"A": 0, "B": 1, "C": 2, "Reject": 3}
    scanner = row.get("scanner", row.get("source", ""))
    scanner_priority = SCANNER_PRIORITY.get(scanner, 99)
    grade = grade_order.get(row.get("grade", ""), 99)
    score = float(row.get("score", 0) or 0)
    return (grade, scanner_priority, -score)


# ── Main ────────────────────────────────────────────────────────────────

def run(
    today: str,
    max_candidates: int,
    model: str,
) -> None:
    print(f"[LLM Review] Date: {today} | Max: {max_candidates} | Model: {model}")

    # Load candidates
    rows = _build_queue(today)
    if not rows:
        print("[LLM Review] No CSV outputs found.")
        print("  Run: python3 scan.py all --export-csv --write-diagnostics")
        sys.exit(1)

    # Apply strict limits
    selected = _limit_queue(rows, max_candidates)
    print(f"[LLM Review] Sending {len(selected)} candidates to {model}...")

    # Format input
    # Prepare input for LLM
    # Use raw CSV content and ask model to assign grades.
    csv_path = OUTPUT / f"llm_review_queue_{today}.csv"
    try:
        csv_content = csv_path.read_text(encoding="utf-8")
    except Exception:
        csv_content = ""
    user_text = (
        "Here is the CSV data for the candidates. Assign a grade (A, B, C, or Reject) for each ticker and output a markdown table with these columns: ticker, grade, scanner, setup_type, one_line_reason, main_risk, invalidation_level_or_condition, what_to_watch_next. Only output the markdown table, no extra text.\n\n"
        + csv_content
    )


    # Call LLM
    # Decide which backend to use: OpenRouter (default) or local Ollama.
    def _ollama_call(model: str, system: str, user: str, temperature: float = 0.1) -> str:
        import json, requests
        url = "http://localhost:11434/v1/chat/completions"
        # Combine system prompt and user text because some Ollama models ignore system messages.
        combined = system + "\n\n" + user
        payload = {
            "model": model,
            "temperature": temperature,
            "messages": [
                {"role": "user", "content": combined},
            ],
        }
        resp = requests.post(url, json=payload, timeout=120)
        resp.raise_for_status()
        data = resp.json()
        choices = data.get("choices", [])
        if not choices:
            raise RuntimeError("No choices returned from Ollama")
        return choices[0]["message"]["content"]

    try:
        if model.startswith("gemma4"):
            reply = _ollama_call(model=model, system=SYSTEM_PROMPT, user=user_text, temperature=0.1)
        else:
            reply = call(model=model, system=SYSTEM_PROMPT, user=user_text, temperature=0.1)
    except Exception as e:
        print(f"[LLM Review] API call failed: {e}")
        sys.exit(1)

    # Process LLM output
    if not reply or not reply.strip():
        print("[LLM Review] LLM returned empty response.")
        sys.exit(1)
    # Try to extract markdown table rows
    ranked = []
    for line in reply.splitlines():
        line = line.strip()
        if not line or line.startswith("|"):
            # split on '|' and remove empty parts
            parts = [p.strip() for p in line.split("|") if p.strip()]
            if len(parts) >= 8:
                # assume order matches fieldnames
                ticker = parts[0]
                grade = parts[1]
                scanner = parts[2]
                setup = parts[3]
                one_line_reason = parts[4]
                main_risk = parts[5]
                invalidation = parts[6]
                next_watch = parts[7]
                ranked.append({
                    "ticker": ticker,
                    "grade": grade,
                    "scanner": scanner,
                    "setup_type": setup,
                    "one_line_reason": one_line_reason,
                    "main_risk": main_risk,
                    "invalidation_level_or_condition": invalidation,
                    "what_to_watch_next": next_watch,
                })
    if not ranked:
        print("[LLM Review] No parseable rows found; saving raw reply.")
        # fallback: write raw reply as txt
        with open(txt_path, "w", encoding="utf-8") as f:
            f.write(reply)
        print(f"[LLM Review] Raw reply saved to {txt_path}")
        sys.exit(0)
    # Add original score for sorting (if available)
    score_map = {r.get("ticker", ""): float(r.get("score", 0) or 0) for r in selected}
    for r in ranked:
        r.setdefault("score", score_map.get(r["ticker"], 0))

    # Sort
    ranked.sort(key=_grade_sort_key)

    # Write outputs
    txt_path = OUTPUT / f"llm_ranked_watchlist_{today}.txt"
    csv_path = OUTPUT / f"llm_ranked_watchlist_{today}.csv"

    txt_path.parent.mkdir(parents=True, exist_ok=True)

    # TXT
    with open(txt_path, "w", encoding="utf-8") as f:
        f.write("LLM REVIEW WATCHLIST - manual review only, not buy/sell signals\n")
        f.write("=" * 100 + "\n")
        f.write(f"Total reviewed: {len(ranked)}\n\n")
        f.write(f"{'Ticker':<10} {'Grade':<6} {'Scanner':<20} {'Setup':<15} {'Score':>5} {'Reason'}\n")
        f.write("-" * 100 + "\n")
        for r in ranked:
            reason = r.get("one_line_reason", "")
            risk = r.get("main_risk", "")
            note = f"{reason} | Risk: {risk}"
            f.write(
                f"{r.get('ticker', ''):<10} {r.get('grade', ''):<6} "
                f"{r.get('scanner', r.get('source', '')):<20} "
                f"{r.get('setup_type', r.get('setup', '')):<15} "
                f"{r.get('score', ''):>5} {note}\n"
            )

    # CSV
    fieldnames = [
        "ticker", "grade", "scanner", "setup_type",
        "one_line_reason", "main_risk",
        "invalidation_level_or_condition", "what_to_watch_next", "score",
    ]
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for r in ranked:
            writer.writerow(r)

    print(f"[LLM Review] Done. {len(ranked)} candidates ranked.")
    print(f"  TXT: {txt_path}")
    print(f"  CSV: {csv_path}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Lightweight LLM review layer for scanner outputs."
    )
    parser.add_argument(
        "--date",
        type=str,
        default=date.today().strftime("%Y%m%d"),
        help="Date suffix (YYYYMMDD) for output files.",
    )
    parser.add_argument(
        "--max",
        type=int,
        default=MAX_TOTAL,
        help=f"Max candidates to review (default: {MAX_TOTAL}).",
    )
    parser.add_argument(
        "--model",
        type=str,
        default="nvidia/llama-3.1-nemotron-ultra-253b-v1",
        help="OpenRouter model to use.",
    )
    args = parser.parse_args()

    run(args.date, args.max, args.model)


if __name__ == "__main__":
    main()