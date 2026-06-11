import os, json, base64, requests, sys
from pathlib import Path

# Local model configuration
API_URL = "http://localhost:11434/api/generate"
MODEL_ID = "llava:13b"

def encode_image(path):
    if not path or not os.path.exists(path):
        return None
    with open(path, "rb") as f:
        # Ollama expects base64 without headers for image data in the payload
        return base64.b64encode(f.read()).decode("utf-8")

def grade_ticker(symbol, zoom_chart, method="SEPA", earnings_date=None):
    z_b64 = encode_image(zoom_chart)
    if not z_b64: return {"symbol": symbol, "grade": "ERR", "verdict": f"Chart missing at {zoom_chart}"}

    context = f" Last earnings: {earnings_date}." if earnings_date else ""

    if method == "QULL_EP":
        p = f"Grade Qull EP.{context} 1. Holding gap high? 2. Quiet Acc (High vol/small green) = Elite. REJECT if gap fading or high vol red. Output JSON only."
    elif method == "QULL_BO":
        p = f"Grade Qull BO.{context} 1. Flag tight? 2. Vol dry-up? 3. Quiet Acc. Rules: High-level consolidation is NOT 'extended' if price is horizontal. REJECT only if price is vertical/parabolic. Output JSON only."
    elif method == "SURF":
        p = f"Grade EMA9/21 Surf.{context} 1. EMA9 > EMA21? 2. Price riding EMA9? 3. Clean pullback? REJECT if momentum is broken or price is far from EMA9. Output JSON only."
    elif method == "SMA50":
        p = f"Grade SMA50 Trend.{context} 1. Price > SMA50? 2. Trend persistence? 3. Any consolidation? REJECT if price is sideways or trend is vertical. Output JSON only."
    else:
        p = f"Grade SEPA VCP.{context} 1. Tightness? 2. Vol dry-up? 3. Quiet Acc vs Squat. Rules: High plateau consolidation is GOOD. Do NOT reject for 'extension' if the stock is building a flat base/handle at the highs. REJECT only if action is loose or vertically parabolic. Output JSON only."

    payload = {
        "model": MODEL_ID,
        "prompt": p,
        "images": [z_b64],
        "format": "json",
        "stream": False
    }
    
    try:
        r = requests.post(API_URL, json=payload, timeout=60)
        r.raise_for_status()
        res = r.json()
        raw_resp = res['response']
        
        # Strip potential thinking blocks or conversational filler
        import re
        json_match = re.search(r'\{.*\}', raw_resp, re.DOTALL)
        if json_match:
            return json.loads(json_match.group(0))
        return json.loads(raw_resp)
    except Exception as e:
        return {"symbol": symbol, "grade": "ERR", "verdict": f"Parsing failed: {str(e)}"}

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("symbol")
    parser.add_argument("chart")
    parser.add_argument("--method", default="SEPA")
    parser.add_argument("--earnings", default=None)
    args, unknown = parser.parse_known_args()
    
    # Simple positional fallback if flags missing
    meth = args.method
    earn = args.earnings
    if not meth and len(sys.argv) > 3: meth = sys.argv[3]
    if not earn and len(sys.argv) > 4: earn = sys.argv[4]

    print(json.dumps(grade_ticker(args.symbol.upper(), args.chart, meth, earn)))
