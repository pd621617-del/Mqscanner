"""MQ Scanner Dashboard — Streamlit.

Run: streamlit run dashboard.py --server.port 8501 --server.headless true
Open: http://localhost:8501
"""
from __future__ import annotations

import json
import re
import sqlite3
import subprocess
import sys
from glob import glob
from io import StringIO
from pathlib import Path
from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

PROJECT_DIR = Path(__file__).parent
OUTPUT_DIR  = Path("/mnt/c/Users/therock/Desktop/Scan outputs")
CACHE_DB    = PROJECT_DIR / "cache" / "market_data.db"
HISTORY_DB  = PROJECT_DIR / "cache" / "scan_history.db"

sys.path.insert(0, str(PROJECT_DIR))

# ── Page ──────────────────────────────────────────────────────────────────────

st.set_page_config(page_title="MQ Scanner", page_icon="📈",
                   layout="wide", initial_sidebar_state="collapsed")

st.markdown("""
<style>
.block-container{padding-top:.6rem;padding-bottom:.2rem}
[data-testid="stAppViewContainer"]{background:#0d1117}
[data-testid="stHeader"]{background:transparent}

/* regime banner */
.regime-bar{font-family:monospace;font-size:13px;padding:10px 18px;
  border-radius:6px;border-left:5px solid;margin-bottom:12px;
  background:rgba(255,255,255,0.04)}

/* count tiles */
.count-tile{background:#12161f;border:1px solid #1e2535;border-radius:10px;
  border-top:3px solid var(--tile-color,#4a5568);
  padding:16px 8px 12px;text-align:center;
  transition:transform .15s;cursor:default}
.count-tile:hover{transform:translateY(-2px);border-color:var(--tile-color,#4a5568)}
.count-tile .lbl{font-size:.66rem;font-weight:700;letter-spacing:.08em;
  color:#6b7fa3;text-transform:uppercase;margin-bottom:6px}
.count-tile .val{font-size:2.2rem;font-weight:900;color:#e8edf8;line-height:1}

/* spotlight metric cards */
.metric-card{background:#12161f;border:1px solid #1e2535;border-radius:8px;
  padding:10px 12px;text-align:center;min-width:0}
.metric-card .m-lbl{font-size:.65rem;color:#6b7fa3;text-transform:uppercase;
  letter-spacing:.07em;margin-bottom:3px}
.metric-card .m-val{font-size:1.15rem;font-weight:700;color:#e8edf8;
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.metric-card .m-val.pos{color:#00e676}
.metric-card .m-val.neg{color:#ff5252}

/* scanner badge */
.badge{display:inline-block;padding:2px 7px;border-radius:4px;
  font-size:.66rem;font-weight:700;letter-spacing:.04em;color:#000}

/* RR chip */
.rr-good{color:#00e676;font-weight:900;font-size:1.5rem}
.rr-ok  {color:#ffd600;font-weight:900;font-size:1.5rem}
.rr-bad {color:#ff5252;font-weight:900;font-size:1.5rem}

/* ticker code block */
code{font-size:1.15rem !important;letter-spacing:.1em;font-weight:700 !important}

/* tighten dataframe row height */
[data-testid="stDataFrame"] td{padding-top:4px !important;padding-bottom:4px !important}

/* tab underline color */
[data-baseweb="tab-highlight"]{background-color:#4c6ef5 !important}
</style>
""", unsafe_allow_html=True)

# ── Constants ─────────────────────────────────────────────────────────────────

REGIME_COLORS = {
    "BULL_STRONG": "#00c853",
    "BULL":        "#69f0ae",
    "CAUTION":     "#ffd600",
    "BEAR":        "#ff1744",
    "UNKNOWN":     "#9e9e9e",
}

SCANNER_COLORS = {
    "Minervini":  "#7c4dff",
    "EP":         "#00b0ff",
    "Para Short": "#ff1744",
    "Breakout":   "#ff6d00",
    "Surf 9/21":  "#00e5ff",
    "Surf Conf.": "#1de9b6",
    "Pullback":   "#69f0ae",
    "SMA50":      "#ffe57f",
}

COL_LABELS = {
    "ticker":"Ticker","price":"Price","pct_change":"Chg%","chg_pct":"Chg%",
    "score":"Score","adr_pct":"ADR%","rel_vol":"RVol",
    "stop_distance_pct":"Stop%","stop_pct":"Stop%",
    "pct_below_52w_high":"52wH↓%","pct_above_52w_low":"52wL↑%",
    "dist_ema9_pct":"vsEMA9","dist_ema21_pct":"vsEMA21",
    "dist_ema10_pct":"vsEMA10","dist_sma50_pct":"vsSMA50",
    "gap_pct":"Gap%","gap_type":"Type","vol_ratio":"Vol×",
    "vol_dryup_ratio":"DryUp×","climax_gain_pct":"Climax%",
    "rollover_pct":"Rollover%","climax_peak":"Peak$",
    "prior_move_pct":"Pole%","prior_move_days":"PoleD",
    "consolidation_days":"FlagD","consolidation_range_pct":"FlagRng%",
    "dist_to_ema10_pct":"vsEMA10","dist_to_52w_high_pct":"52wH↓%",
    "confluence_width_pct":"Conf%","setup_label":"Setup","setup":"Setup",
    "supp":"Supp","eps_growth_yoy":"EPS%","revenue_growth_yoy":"Rev%",
    "weekly_trend_pass":"Wkly","has_fundamentals":"Fund",
    "in_pullback_zone":"PBZone","sma50_rising":"SMA50↑",
    "macd_hist":"MACDh","macd_confirm":"MACD+","macd_bullish":"MACD+",
    "macd_hist_rising":"MACDh↑","stop":"Stop$","target":"Target$",
    "stop_5d":"Stop$","notes":"Notes","dollar_vol_20d":"DolVol",
}

# ── Helpers ───────────────────────────────────────────────────────────────────

def available_dates():
    files = sorted(glob(str(OUTPUT_DIR / "sepa_*.csv")), reverse=True)
    return [Path(f).stem.split("_",1)[1] for f in files]

def fmt_date(d):
    return f"{d[:4]}-{d[4:6]}-{d[6:]}" if len(d)==8 else d

def pick(df, *cols):
    return [c for c in cols if c in df.columns]

def relabel(df):
    return df.rename(columns={k:v for k,v in COL_LABELS.items() if k in df.columns})

def _sorted(df):
    return df.sort_values("score", ascending=False) if "score" in df.columns else df

def fmt_price(v):
    try: return f"${float(v):,.2f}"
    except: return "—"

def fmt_pct(v):
    try: return f"{float(v):+.1f}%"
    except: return "—"

def rr_ratio(entry, stop, target):
    """Return (ratio_float, label_str) or None."""
    try:
        e, s, t = float(entry), float(stop), float(target)
        risk   = abs(e - s)
        reward = abs(t - e)
        if risk == 0: return None
        ratio = reward / risk
        return ratio, f"{ratio:.1f}:1"
    except: return None

def rr_html(ratio_label):
    if ratio_label is None: return ""
    r, label = ratio_label
    cls = "rr-good" if r >= 2.0 else ("rr-ok" if r >= 1.3 else "rr-bad")
    return f'<span class="{cls}">R:R {label}</span>'

def score_color(val):
    try:
        v = float(val)
        if v >= 90: return "background-color:#1b5e20;color:#fff"
        if v >= 70: return "background-color:#2e7d32;color:#fff"
        if v >= 50: return "background-color:#33691e;color:#fff"
    except: pass
    return ""

def chg_color(val):
    try:
        v = float(val)
        if v > 0: return "color:#00c853;font-weight:600"
        if v < 0: return "color:#ef5350;font-weight:600"
    except: pass
    return ""

def style_table(df):
    s = df.style
    for c in df.columns:
        raw = c
        if raw in ("Score","score"):  s = s.map(score_color, subset=[c])
        if raw in ("Chg%","pct_change","chg_pct"): s = s.map(chg_color, subset=[c])
    return s

# ── Loaders ───────────────────────────────────────────────────────────────────

@st.cache_data(ttl=60)
def load_regime(date):
    path = OUTPUT_DIR / f"llm_review_queue_{date}.csv"
    if not path.exists(): return {}
    with open(path) as f: first = f.readline().strip()
    if not first.startswith("#"): return {}
    text = first.lstrip("#").strip()
    regime = "UNKNOWN"
    for r in ("BULL_STRONG","BULL","CAUTION","BEAR"):
        if r in text: regime=r; break
    spy = re.search(r"SPY .+", text)
    return {"regime":regime,"display":text,"spy":spy.group(0) if spy else ""}

@st.cache_data(ttl=60)
def load_minervini(date):
    p = OUTPUT_DIR/f"sepa_{date}.csv"
    return _sorted(pd.read_csv(p)) if p.exists() else pd.DataFrame()

@st.cache_data(ttl=60)
def load_surf_ema921(date):
    p = OUTPUT_DIR/f"surf_ema921_{date}.csv"
    return _sorted(pd.read_csv(p)) if p.exists() else pd.DataFrame()

@st.cache_data(ttl=60)
def load_surf_confluence(date):
    p = OUTPUT_DIR/f"surf_{date}.csv"
    return _sorted(pd.read_csv(p)) if p.exists() else pd.DataFrame()

@st.cache_data(ttl=60)
def load_sma50(date):
    p = OUTPUT_DIR/f"sma50_trend_{date}.csv"
    return _sorted(pd.read_csv(p)) if p.exists() else pd.DataFrame()

@st.cache_data(ttl=60)
def load_qull(date):
    p = OUTPUT_DIR/f"qullamaggie_{date}.csv"
    if not p.exists(): return pd.DataFrame(),pd.DataFrame(),pd.DataFrame()
    sections: dict[str,list] = {}; cur = None
    for line in p.read_text().splitlines():
        s=line.strip()
        if s in ("EP","PARABOLIC","BREAKOUT"): cur=s; sections[cur]=[]
        elif cur: sections[cur].append(line)
    def parse(name):
        if name not in sections: return pd.DataFrame()
        raw="\n".join(l for l in sections[name] if l.strip())
        if not raw: return pd.DataFrame()
        try: return _sorted(pd.read_csv(StringIO(raw)))
        except: return pd.DataFrame()
    return parse("EP"),parse("PARABOLIC"),parse("BREAKOUT")

@st.cache_data(ttl=60)
def load_pullback(date):
    p = OUTPUT_DIR/f"pullback_{date}.txt"
    if not p.exists(): return pd.DataFrame()
    lines = p.read_text().splitlines()
    hdr = next((i for i,l in enumerate(lines) if "Ticker" in l and "Price" in l), None)
    if hdr is None: return pd.DataFrame()
    rows=[]
    for line in lines[hdr+2:]:
        s=line.strip()
        if not s or set(s)<={"-","="}: continue
        parts=s.split(maxsplit=9)
        if len(parts)<9: continue
        try:
            rows.append({"ticker":parts[0],"price":float(parts[1]),
                "chg_pct":float(parts[2]),"setup":parts[3],
                "stop_pct":float(parts[4]),"supp":int(parts[5]),
                "rel_vol":float(parts[6]),"adr_pct":float(parts[7]),
                "score":int(parts[8]),"notes":parts[9] if len(parts)>9 else ""})
        except: continue
    df=pd.DataFrame(rows)
    return _sorted(df) if not df.empty else df

@st.cache_data(ttl=60)
def load_overlap(date):
    p=OUTPUT_DIR/f"overlap_{date}.csv"
    return pd.read_csv(p) if p.exists() else pd.DataFrame()

@st.cache_data(ttl=120)
def load_streaks():
    if not HISTORY_DB.exists(): return pd.DataFrame()
    conn=sqlite3.connect(str(HISTORY_DB))
    df=pd.read_sql("SELECT scanner_name,ticker,streak,first_seen,last_seen "
                   "FROM scan_history ORDER BY streak DESC",conn)
    conn.close(); return df

def make_top_picks(df_m,ep,para,brk,df_s9,df_sc,df_pb,df_sm):
    pieces=[]
    for label,df in [("Minervini",df_m),("EP",ep),("Para Short",para),
                     ("Breakout",brk),("Surf 9/21",df_s9),("Surf Conf.",df_sc),
                     ("Pullback",df_pb),("SMA50",df_sm)]:
        if df.empty or "score" not in df.columns: continue
        for _,r in df.head(5).iterrows():
            pieces.append({
                "Scanner":label,"ticker":r.get("ticker",""),"price":r.get("price",0),
                "score":r.get("score",0),
                "_stop": r.get("stop", r.get("stop_5d", None)),
                "_target": r.get("target", None),
                "_stop_pct": r.get("stop_distance_pct", r.get("stop_pct", None)),
                "notes": str(r.get("notes",""))[:50],
            })
    if not pieces: return pd.DataFrame()
    df=pd.DataFrame(pieces).sort_values("score",ascending=False).drop_duplicates("ticker").head(15)
    return df.reset_index(drop=True)

# ── Chart ─────────────────────────────────────────────────────────────────────

@st.cache_data(ttl=300)
def load_chart(ticker: str, row_json: str = "", lookback: int = 120) -> go.Figure | None:
    """row_json is json.dumps of the selected row dict for stop/target annotations."""
    if not CACHE_DB.exists(): return None
    conn=sqlite3.connect(str(CACHE_DB))
    row=conn.execute("SELECT data FROM cache WHERE symbol=? AND provider='yf_daily' "
                     "AND interval='2y' LIMIT 1",(ticker.upper(),)).fetchone()
    conn.close()
    if not row: return None
    bars=json.loads(row[0]).get("bars",[])
    if len(bars)<20: return None

    from indicators import ema as calc_ema, sma as calc_sma

    all_df=pd.DataFrame(bars)
    all_df["date"]=pd.to_datetime(all_df["date"])
    closes=all_df["close"].tolist(); vols=all_df["volume"].tolist()

    e9=calc_ema(closes,9); e21=calc_ema(closes,21)
    s50=calc_sma(closes,50); s200=calc_sma(closes,200)

    df=all_df.tail(lookback).reset_index(drop=True); n=len(df)
    def tn(a): a=list(a); return a[-n:] if len(a)>=n else [None]*(n-len(a))+a

    avg_v=[]
    for i in range(len(vols)-n,len(vols)):
        w=vols[max(0,i-19):i+1]; avg_v.append(sum(w)/len(w))

    fig=make_subplots(rows=2,cols=1,shared_xaxes=True,
                      row_heights=[0.73,0.27],vertical_spacing=0.02)

    fig.add_trace(go.Candlestick(
        x=df["date"],open=df["open"],high=df["high"],low=df["low"],close=df["close"],
        name=ticker.upper(),showlegend=False,
        increasing_line_color="#26a69a",decreasing_line_color="#ef5350",
        increasing_fillcolor="#26a69a",decreasing_fillcolor="#ef5350",
    ),row=1,col=1)

    for arr,name,color,width,dash in [
        (e9,"EMA9","#ff6b35",1.5,"solid"),
        (e21,"EMA21","#4ecdc4",1.5,"solid"),
        (s50,"SMA50","#ffe66d",1.5,"dot"),
        (s200,"SMA200","#ab47bc",1.2,"dash"),
    ]:
        fig.add_trace(go.Scatter(x=df["date"],y=tn(arr),name=name,mode="lines",
            line=dict(color=color,width=width,dash=dash)),row=1,col=1)

    # ── Stop / target annotations ──────────────────────────────────────────
    if row_json:
        try:
            rd = json.loads(row_json)
            entry  = float(rd.get("price") or 0)
            stop_p = None
            tgt_p  = None
            # Dollar stop
            for c in ("stop","stop_5d"):
                v = rd.get(c)
                if v and float(v) > 0:
                    stop_p = float(v); break
            # Pct-based stop fallback
            if stop_p is None and entry:
                for c in ("stop_distance_pct","stop_pct"):
                    v = rd.get(c)
                    if v:
                        stop_p = entry * (1 - abs(float(v))/100); break
            # Target
            v = rd.get("target")
            if v and float(v) > 0:
                tgt_p = float(v)

            x0, x1 = df["date"].iloc[0], df["date"].iloc[-1]

            if stop_p:
                fig.add_shape(type="line",xref="x",yref="y",
                    x0=x0,x1=x1,y0=stop_p,y1=stop_p,
                    line=dict(color="#ff5252",width=1.5,dash="dash"),row=1,col=1)
                fig.add_annotation(x=x1,y=stop_p,text=f" Stop {fmt_price(stop_p)}",
                    showarrow=False,xanchor="left",yanchor="bottom",
                    font=dict(color="#ff5252",size=10),row=1,col=1)
            if tgt_p:
                fig.add_shape(type="line",xref="x",yref="y",
                    x0=x0,x1=x1,y0=tgt_p,y1=tgt_p,
                    line=dict(color="#69f0ae",width=1.5,dash="dash"),row=1,col=1)
                fig.add_annotation(x=x1,y=tgt_p,text=f" Target {fmt_price(tgt_p)}",
                    showarrow=False,xanchor="left",yanchor="top",
                    font=dict(color="#69f0ae",size=10),row=1,col=1)
            # Risk/reward shading
            if stop_p and tgt_p and entry:
                fig.add_shape(type="rect",xref="paper",yref="y",
                    x0=0,x1=1,y0=min(stop_p,entry),y1=max(stop_p,entry),
                    fillcolor="rgba(239,83,80,0.07)",line_width=0,row=1,col=1)
                fig.add_shape(type="rect",xref="paper",yref="y",
                    x0=0,x1=1,y0=min(tgt_p,entry),y1=max(tgt_p,entry),
                    fillcolor="rgba(38,166,154,0.07)",line_width=0,row=1,col=1)
        except Exception:
            pass

    vol_colors=["#26a69a" if c>=o else "#ef5350"
                for c,o in zip(df["close"],df["open"])]
    fig.add_trace(go.Bar(x=df["date"],y=df["volume"],marker_color=vol_colors,
                         showlegend=False,opacity=0.55,name="Vol"),row=2,col=1)
    fig.add_trace(go.Scatter(x=df["date"],y=avg_v,mode="lines",showlegend=False,
                             name="AvgVol",line=dict(color="#9e9e9e",width=1.2,dash="dot")),
                             row=2,col=1)

    fig.update_layout(
        height=520,margin=dict(l=0,r=60,t=40,b=0),
        paper_bgcolor="#0e1117",plot_bgcolor="#161b22",
        font=dict(color="#ddd",size=11),
        xaxis_rangeslider_visible=False,
        legend=dict(orientation="h",y=1.09,x=0,bgcolor="rgba(0,0,0,0)",font_size=11),
        title=dict(text=f"<b>{ticker.upper()}</b>",font=dict(size=16,color="#fff"),x=0.01),
    )
    # Zoom to recent lookback period (default 120 points) to avoid full‑range view
    if not df.empty:
        # Ensure lookback does not exceed data length
        lb = min(lookback, len(df))
        start_date = df['date'].iloc[-lb]
        end_date = df['date'].iloc[-1]
        fig.update_xaxes(range=[start_date, end_date])
    fig.update_yaxes(gridcolor="#1e2433",zeroline=False,tickfont_size=10)
    fig.update_xaxes(gridcolor="#1e2433",showgrid=False,tickfont_size=10)
    return fig

# ── Spotlight (right pane) ────────────────────────────────────────────────────

def spotlight(df: pd.DataFrame, idx: int) -> None:
    row = df.iloc[idx]
    ticker = str(row.get("ticker",""))
    cols = set(df.columns)

    # Ticker copy block
    st.code(ticker, language=None)

    # Chart with annotations
    row_json = json.dumps({k: (None if pd.isna(v) else v)
                           for k, v in row.items()
                           if isinstance(v, (int, float, str)) or v is None})
    fig = load_chart(ticker, row_json=row_json)
    if fig:
        st.plotly_chart(fig, use_container_width=True, key=f"ch_{ticker}_{idx}")
    else:
        st.warning(f"No chart data for **{ticker}** in cache.")
        return

    # Key metrics row
    price = row.get("price")
    stop_p = None
    tgt_p  = None
    for c in ("stop","stop_5d"):
        v = row.get(c)
        if v and pd.notna(v) and float(v) > 0: stop_p = float(v); break
    if stop_p is None and price:
        for c in ("stop_distance_pct","stop_pct"):
            v = row.get(c)
            if v and pd.notna(v): stop_p = float(price)*(1-abs(float(v))/100); break
    v = row.get("target")
    if v and pd.notna(v) and float(v) > 0: tgt_p = float(v)

    rr = rr_ratio(price, stop_p, tgt_p) if (price and stop_p and tgt_p) else None

    # Build metric list
    mc = []
    if price:        mc.append(("Price", fmt_price(price)))
    if "pct_change" in cols: mc.append(("Chg%", fmt_pct(row["pct_change"])))
    if "chg_pct"    in cols: mc.append(("Chg%", fmt_pct(row["chg_pct"])))
    if "score"      in cols: mc.append(("Score", int(row["score"])))
    if "adr_pct"    in cols: mc.append(("ADR%", f"{row['adr_pct']:.1f}%"))
    if "rel_vol"    in cols: mc.append(("RVol",  f"{row['rel_vol']:.2f}×"))
    if stop_p:               mc.append(("Stop$",  fmt_price(stop_p)))
    if tgt_p:                mc.append(("Target$",fmt_price(tgt_p)))
    for c,lbl in [("gap_pct","Gap%"),("climax_gain_pct","Climax%"),
                  ("rollover_pct","Rollover%"),("prior_move_pct","Pole%"),
                  ("eps_growth_yoy","EPS%"),("pct_below_52w_high","52wH↓%"),
                  ("dist_sma50_pct","vsSMA50")]:
        if c in cols and pd.notna(row.get(c)):
            mc.append((lbl, f"{float(row[c]):.1f}%"))
            break  # one extra context metric is enough

    shown = mc[:6]
    if shown:
        mcols = st.columns(len(shown))
        for col, (lbl, val) in zip(mcols, shown):
            # Determine value color class (pos/neg/neutral)
            vstr = str(val)
            cls = ""
            if vstr.startswith("+") or (vstr.replace("%","").replace("×","").replace("$","").replace(",","").replace(".","").lstrip("-").isnumeric() and not vstr.startswith("-") and lbl in ("Chg%","RVol")):
                cls = " pos"
            elif vstr.startswith("-") and "%" in vstr:
                cls = " neg"
            col.markdown(
                f'<div class="metric-card">'
                f'<div class="m-lbl">{lbl}</div>'
                f'<div class="m-val{cls}">{val}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )

    # R:R badge
    if rr:
        st.markdown(rr_html(rr), unsafe_allow_html=True)

    # Notes
    for nc in ("notes","Notes"):
        if nc in cols:
            note = str(row.get(nc,"")).strip()
            if note: st.caption(f"📝  {note}"); break

# ── Quick preset filter ───────────────────────────────────────────────────────

def preset_filter(df: pd.DataFrame, key: str) -> pd.DataFrame:
    """Renders filter buttons + score slider; returns filtered df."""
    if df.empty: return df
    b1,b2,b3,b4,bslide = st.columns([1,1,1,1,4])
    preset = st.session_state.get(f"preset_{key}", "All")
    if b1.button("All",     key=f"p_all_{key}"):  preset="All"
    if b2.button("Score 80+",key=f"p_80_{key}"): preset="80+"
    if b3.button("Score 90+",key=f"p_90_{key}"): preset="90+"
    if b4.button("Top 10",  key=f"p_t10_{key}"): preset="Top10"
    st.session_state[f"preset_{key}"] = preset

    with bslide:
        min_sc = st.slider("Min score",0,100,0,5,key=f"sc_{key}",
                           label_visibility="collapsed")

    if preset == "80+":   df = df[df["score"]>=80] if "score" in df.columns else df
    elif preset == "90+": df = df[df["score"]>=90] if "score" in df.columns else df
    elif preset == "Top10": df = df.head(10)
    elif min_sc > 0:      df = df[df["score"]>=min_sc] if "score" in df.columns else df
    return df.reset_index(drop=True)

# ── Scanner view: table + spotlight ──────────────────────────────────────────

def scanner_view(df, compact_cols, key, ticker_col="ticker", score_col="score"):
    if df.empty:
        st.info("No candidates for this date.")
        return

    df = preset_filter(df, key)
    if df.empty:
        st.info("No candidates matching that filter.")
        return

    st.markdown(
        f'<div style="color:#6b7fa3;font-size:.8rem;margin-bottom:6px">'
        f'<b style="color:#c9d1e0">{len(df)}</b> candidates &nbsp;·&nbsp; click a row to chart it</div>',
        unsafe_allow_html=True,
    )
    avail   = pick(df, *compact_cols)
    display = relabel(df[avail])

    left, right = st.columns([4, 6], gap="large")

    with left:
        ev = st.dataframe(style_table(display), use_container_width=True,
                          hide_index=True, height=580,
                          selection_mode="single-row", on_select="rerun",
                          key=f"tbl_{key}")
    rows = ev.selection.rows if ev and ev.selection else []
    idx  = rows[0] if rows else 0

    with right:
        if ticker_col in df.columns:
            spotlight(df, idx)

# ── Sidebar ───────────────────────────────────────────────────────────────────

with st.sidebar:
    st.title("📈 MQ Scanner")
    dates = available_dates()
    if not dates:
        st.error(f"No outputs found.\n{OUTPUT_DIR}"); st.stop()

    selected = st.selectbox("Scan date", dates, format_func=fmt_date)
    ri = load_regime(selected)
    regime = ri.get("regime","UNKNOWN")
    color  = REGIME_COLORS.get(regime,"#9e9e9e")
    fg     = "#000" if regime in ("BULL_STRONG","BULL","CAUTION") else "#fff"

    st.markdown(
        f'<div style="background:linear-gradient(135deg,{color}22,{color}44);'
        f'border:1px solid {color}88;border-left:4px solid {color};'
        f'color:{color};padding:10px 14px;border-radius:8px;font-weight:800;'
        f'text-align:center;margin-top:8px;font-size:15px;letter-spacing:.05em">'
        f'{regime}</div>', unsafe_allow_html=True)
    if ri.get("spy"): st.caption(ri["spy"])

    st.divider()
    if st.button("▶  Run Full Scan", type="primary", use_container_width=True):
        with st.status("Running scan…", expanded=True) as status:
            proc=subprocess.Popen(
                [sys.executable,"scan.py","all","--export-csv","--write-diagnostics"],
                cwd=str(PROJECT_DIR),stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
            for line in proc.stdout: st.write(line.rstrip())
            proc.wait()
            status.update(label="✅ Done" if proc.returncode==0 else "❌ Failed",
                          state="complete" if proc.returncode==0 else "error")
        st.cache_data.clear(); st.rerun()
    st.divider()
    st.caption(f"Date: {fmt_date(selected)}")

# ── Tabs ──────────────────────────────────────────────────────────────────────

tab_ov,tab_mini,tab_qull,tab_surf,tab_pb,tab_sma = st.tabs([
    "Overview","Minervini","Qullamaggie","Surf","Pullback","SMA50"])

# ── Overview ──────────────────────────────────────────────────────────────────

with tab_ov:
    if ri:
        spy_line = f" &nbsp;|&nbsp; {ri['spy']}" if ri.get("spy") else ""
        st.markdown(
            f'<div class="regime-bar" style="border-color:{color}">'
            f'<span style="color:{color};font-weight:800;font-size:14px">{regime}</span>'
            f'<span style="color:#aab4cc;font-size:12px">{spy_line}'
            f' &nbsp;|&nbsp; {fmt_date(selected)}</span>'
            f'</div>',
            unsafe_allow_html=True,
        )

    df_m=load_minervini(selected); ep,para,brk=load_qull(selected)
    df_s9=load_surf_ema921(selected); df_sc=load_surf_confluence(selected)
    df_pb=load_pullback(selected); df_sm=load_sma50(selected)
    df_ov=load_overlap(selected)

    # Count tiles
    st.markdown("#### Candidates today")
    tiles=[("Minervini",len(df_m)),("EP",len(ep)),("Para Short",len(para)),
           ("Breakout",len(brk)),("Surf 9/21",len(df_s9)),("Surf Conf.",len(df_sc)),
           ("Pullback",len(df_pb)),("SMA50",len(df_sm))]
    for col,(lbl,cnt) in zip(st.columns(8),tiles):
        c = SCANNER_COLORS.get(lbl, "#4a5568")
        col.markdown(
            f'<div class="count-tile" style="--tile-color:{c}">'
            f'<div class="lbl">{lbl}</div>'
            f'<div class="val">{cnt}</div></div>',
            unsafe_allow_html=True,
        )

    st.divider()

    # Top picks
    top = make_top_picks(df_m,ep,para,brk,df_s9,df_sc,df_pb,df_sm)
    if not top.empty:
        st.markdown("#### 🏆 Top picks today")
        tp_l, tp_r = st.columns([3,5], gap="large")
        with tp_l:
            # Build display table with scanner badge color + R:R
            disp = top[["Scanner","ticker","price","score","notes"]].copy()
            # Add R:R where possible
            rr_vals=[]
            for _,r in top.iterrows():
                entry=r.get("price"); s=r.get("_stop"); t=r.get("_target")
                rr=rr_ratio(entry,s,t)
                rr_vals.append(rr[1] if rr else "—")
            disp.insert(3,"R:R",rr_vals)
            tp_ev = st.dataframe(
                disp.rename(columns={"ticker":"Ticker","price":"Price","score":"Score","notes":"Notes"}),
                use_container_width=True, hide_index=True, height=460,
                selection_mode="single-row", on_select="rerun", key="tbl_top")
        with tp_r:
            tp_rows = tp_ev.selection.rows if tp_ev and tp_ev.selection else []
            tp_idx  = tp_rows[0] if tp_rows else 0
            tp_tick = str(top.iloc[tp_idx]["ticker"])
            st.code(tp_tick, language=None)
            tp_row_json = json.dumps({
                "price": top.iloc[tp_idx].get("price"),
                "stop":  top.iloc[tp_idx].get("_stop"),
                "target":top.iloc[tp_idx].get("_target"),
            })
            fig = load_chart(tp_tick, row_json=tp_row_json)
            if fig: st.plotly_chart(fig, use_container_width=True, key=f"chart_top_{tp_tick}")

    st.divider()

    # Overlap
    if not df_ov.empty and "scanner_count" in df_ov.columns:
        high=df_ov[df_ov["scanner_count"]>=3].sort_values("scanner_count",ascending=False)
        if not high.empty:
            st.markdown(f"#### 🔥 High conviction — {len(high)} in 3+ scanners")
            ov_l,ov_r=st.columns([2,3],gap="medium")
            with ov_l:
                ov_ev=st.dataframe(high,use_container_width=True,hide_index=True,
                    selection_mode="single-row",on_select="rerun",key="tbl_ov",height=260)
            with ov_r:
                ov_rows=ov_ev.selection.rows if ov_ev and ov_ev.selection else []
                ov_tick=str(high.iloc[ov_rows[0] if ov_rows else 0]["ticker"])
                st.code(ov_tick,language=None)
                fig=load_chart(ov_tick)
                if fig: st.plotly_chart(fig,use_container_width=True,key=f"chart_ov_{ov_tick}")
        st.markdown(f"#### All overlap ({len(df_ov)} tickers in 2+ scanners)")
        st.dataframe(df_ov.sort_values("scanner_count",ascending=False),
                     use_container_width=True,hide_index=True)

    st.divider()

    # Streaks
    df_hist=load_streaks()
    if not df_hist.empty:
        c1,c2=st.columns(2)
        with c1:
            st.markdown("#### ⭐ Streak leaders (≥5 days)")
            leaders=df_hist[df_hist["streak"]>=5].head(30)
            if not leaders.empty:
                st.dataframe(
                    leaders[pick(leaders,"ticker","scanner_name","streak","first_seen")],
                    use_container_width=True, hide_index=True,
                )
            else:
                st.info("None yet.")
        with c2:
            st.markdown("#### 🆕 New today")
            latest=df_hist["last_seen"].max()
            new=df_hist[(df_hist["last_seen"]==latest)&(df_hist["streak"]==1)].head(30)
            if not new.empty:
                st.dataframe(
                    new[pick(new,"ticker","scanner_name","first_seen")],
                    use_container_width=True, hide_index=True,
                )
            else:
                st.info("None.")

# ── Minervini ─────────────────────────────────────────────────────────────────

with tab_mini:
    df_mini_all = load_minervini(selected)
    _MINI_COLS = ["ticker","price","pct_change","score","stop_distance_pct",
                  "pct_below_52w_high","adr_pct","rel_vol","eps_growth_yoy","weekly_trend_pass"]

    if "tier" in df_mini_all.columns:
        strict_df = df_mini_all[df_mini_all["tier"]=="Strict SEPA"].reset_index(drop=True)
        watch_df  = df_mini_all[df_mini_all["tier"]=="Technical Watch"].reset_index(drop=True)
        sub_s, sub_w = st.tabs([
            f"⭐ Strict SEPA  ({len(strict_df)})",
            f"👁  Tech Watch  ({len(watch_df)})",
        ])
        with sub_s:
            scanner_view(strict_df, compact_cols=_MINI_COLS, key="mini_s")
        with sub_w:
            scanner_view(watch_df,  compact_cols=_MINI_COLS, key="mini_w")
    else:
        st.header("Minervini SEPA")
        scanner_view(df_mini_all, compact_cols=_MINI_COLS, key="mini")

# ── Qullamaggie ───────────────────────────────────────────────────────────────

with tab_qull:
    st.header("Qullamaggie")
    ep,para,brk=load_qull(selected)
    sub_ep,sub_para,sub_brk=st.tabs([
        f"⚡ EP  ({len(ep)})",f"📉 Para Short  ({len(para)})",f"🚀 Breakout  ({len(brk)})"])

    with sub_ep:
        scanner_view(ep,
            compact_cols=["ticker","price","score","gap_pct","gap_type","vol_ratio","adr_pct"],
            key="ep")
    with sub_para:
        st.caption("SHORT setup — entry at current price, stop above EMA9/recent high, 2:1 target.")
        scanner_view(para,
            compact_cols=["ticker","price","score","climax_gain_pct","rollover_pct","adr_pct","rel_vol"],
            key="para")
    with sub_brk:
        scanner_view(brk,
            compact_cols=["ticker","price","score","prior_move_pct","prior_move_days",
                          "consolidation_days","vol_dryup_ratio"],
            key="brk")

# ── Surf ──────────────────────────────────────────────────────────────────────

with tab_surf:
    st.header("Surf EMA9/21")
    df_s9=load_surf_ema921(selected); df_sc=load_surf_confluence(selected)
    sub_s9,sub_sc=st.tabs([f"🏄 EMA 9/21  ({len(df_s9)})",f"🌊 Confluence  ({len(df_sc)})"])
    with sub_s9:
        scanner_view(df_s9,
            compact_cols=["ticker","price","pct_change","score",
                          "dist_ema9_pct","adr_pct","rel_vol","macd_confirm"],
            key="surf9")
    with sub_sc:
        scanner_view(df_sc,
            compact_cols=["ticker","price","pct_change","score",
                          "setup_label","confluence_width_pct","adr_pct","rel_vol"],
            key="surfc")

# ── Pullback ──────────────────────────────────────────────────────────────────

with tab_pb:
    st.header("Tight-Risk Pullback")
    scanner_view(load_pullback(selected),
        compact_cols=["ticker","price","chg_pct","score","setup","stop_pct","supp","rel_vol","adr_pct"],
        key="pb")

# ── SMA50 ─────────────────────────────────────────────────────────────────────

with tab_sma:
    st.header("SMA50 Trend Following")
    df_sma=load_sma50(selected)
    if not df_sma.empty and "in_pullback_zone" in df_sma.columns:
        if st.toggle("Pullback zone only (±5% of SMA50)",value=False):
            df_sma=df_sma[df_sma["in_pullback_zone"]==1].reset_index(drop=True)
    scanner_view(df_sma,
        compact_cols=["ticker","price","pct_change","score",
                      "dist_sma50_pct","in_pullback_zone","rel_vol","adr_pct"],
        key="sma")
