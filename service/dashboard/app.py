"""Oracle dashboard (HANDOFF §8 W3). Run: streamlit run service/dashboard/app.py"""
import os
import sys
from datetime import UTC, datetime, timedelta
from html import escape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from client import EMBEDDED_BADGE, RECORDED, ApiError, Client, api_alive

# Console palette, light values. Plotly can't read CSS variables, so CSS repaints these exact colours in dark mode.
INK, MUTED, GRID, HUE, HUE_BAND = "#17130f", "#4f4a41", "#ddd9cf", "#0f4fa8", "rgba(15,79,168,0.16)"
BASELINE, LIMIT = "#8a8478", "#5c564c"
ACCURACY_MD = Path(__file__).resolve().parents[2] / "forecasting" / "results" / "accuracy.md"
BACKTEST_DIR = ACCURACY_MD.parent / "backtest"  # forecasting.backtest writes one <dataset>-w<window>.json per run
ACCURACY_MODELS = (("arima", "ARIMA", HUE), ("lstm", "LSTM", INK), ("same-time-yesterday", "Same time yesterday", BASELINE))
ACCURACY_TITLE = "Single held-out day (older model)"
ACCURACY_CAPTION = ("One held-out day per dataset, scored with the earlier ARIMA model, before the forecast switched to "
                    "ARIMA for the first hour and same time yesterday after it. Kept for the LSTM comparison; "
                    "the current model is in the Backtest summary above.")
BACKTEST_CAPTION = ("Walk-forward backtest: MAPE % of the forecast against same time yesterday, on the same origins, "
                    "1 h, 6 h and 24 h ahead. Lower is better. Wikipedia and Azure rows at 24, 48 and 168 h windows come "
                    "from earlier code; datasets with no baseline to compare (aws-nov7, not re-run) are left out. "
                    "Details in forecasting/results/backtest.md.")
SCORING_PENDING = ("Fills in on a live run: each forecast, refit on the last {h} h of data, is scored against what "
                   "actually happened 1 h, 6 h and 24 h after it was made.")
MEM_LIMIT_PCT = 85  # Member 1's AWS run: RAM, not CPU, binds on t3.micro (~620 rpm); dashboard-only marker


# ---------- pure helpers (tested in service/tests/test_dashboard.py) ----------
def parse(ts: str) -> datetime:
    return datetime.fromisoformat(ts)


def duration(minutes: float) -> str:
    m = max(0, round(minutes))
    d, rem = divmod(m, 1440)
    h, mm = divmod(rem, 60)
    return " ".join(p for p in (f"{d} d" if d else "", f"{h} h" if h else "", f"{mm} min") if p)


def age_text(generated_at: str | None, now: datetime) -> str:
    if not generated_at:
        return "update time unknown"
    return f"updated {duration((now - parse(generated_at)).total_seconds() / 60)} ago"


def accuracy_text(c2: dict) -> str:
    acc = c2.get("accuracy") or {}
    if acc.get("mape_pct") is None:
        return f"{c2.get('model', '?')} · not enough history yet"
    rmse = f", RMSE {acc['rmse']:.1f}" if acc.get("rmse") is not None else ""
    m = acc.get("holdout_minutes")  # how much held-out data the MAPE was scored on (Member 2, #33)
    window = f" (last {m // 60} h)" if m and m % 60 == 0 else (f" (last {m} min)" if m else "")
    return f"{c2.get('model', '?')} · MAPE {acc['mape_pct']:.1f}%{window}{rmse}"


def countdown(exhaustion_at: str | None, threshold: float, now: datetime) -> tuple[str, str]:
    """-> (text, level) with level in ok | warning | critical."""
    if not exhaustion_at:
        return "No exhaustion in the next 24 h", "ok"
    left = (parse(exhaustion_at) - now).total_seconds() / 60
    when = parse(exhaustion_at).strftime("%H:%M UTC")
    if left <= 0:
        return f"CPU passed {threshold:g}% at {when}", "critical"
    level = "critical" if left < 60 else "warning" if left < 360 else "ok"
    return f"CPU reaches {threshold:g}% in {duration(left)} ({when})", level


def low_confidence_text(n_rows: int | None, mape: float | None = None) -> str:
    if mape is not None:  # a measured model whose held-out error is too high
        return f"Low confidence: forecast error {mape:.0f}% on held-out data; numbers may be unrealistic"
    rows = f"only {n_rows} rows of history" if n_rows is not None else "little history"
    return f"Low confidence: {rows}, simple model; numbers may be unrealistic"


def backtest_table(folder: Path = BACKTEST_DIR) -> list[dict]:
    """Rows for the backtest panel from forecasting/results/backtest/*.json: per dataset and window, model vs
    baseline MAPE at 1/6/24 h on the same origins (only where the baseline exists). [] if the folder is missing."""
    import json
    rows = []
    for f in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        try:
            s = json.loads(f.read_text())
            row = {"Dataset": s["dataset"], "Window": f"{s['window_hours']:g} h", "Origins": s["origins"]}
            for h in ("1h", "6h", "24h"):
                v = s["horizons"].get(h) or {}
                both = v.get("n_with_baseline")
                row[f"{h} model"] = f"{v['mape_mean_where_baseline']:.2f}" if both else "—"
                row[f"{h} baseline"] = f"{v['baseline_mean']:.2f}" if both else "—"
            if any(row[f"{h} model"] != "—" for h in ("1h", "6h", "24h")):  # all dashes says nothing: leave it out
                rows.append(row)
        except (ValueError, KeyError, TypeError):  # a malformed summary is skipped, not a crashed page
            continue
    return sorted(rows, key=lambda r: (r["Dataset"], float(r["Window"].split()[0])))


def accuracy_table(path: Path = ACCURACY_MD) -> list[dict]:
    """Main table of accuracy.md as [{dataset, arima, lstm, same-time-yesterday}] (MAPE %); [] if missing or unreadable."""
    if not path.is_file():
        return []
    cols, by_dataset = None, {}
    for line in path.read_text().splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if cols is None:
            if line.startswith("|") and cells[:2] == ["dataset", "model"] and "MAPE %" in cells:
                cols = cells
        elif not line.startswith("|"):
            break
        elif len(cells) == len(cols) and not set(cells[0]) <= {"-"}:
            model = next((m for m, _, _ in ACCURACY_MODELS if cells[1].startswith(m)), None)
            if model:
                try:
                    by_dataset.setdefault(cells[0], {"dataset": cells[0]})[model] = float(cells[cols.index("MAPE %")])
                except ValueError:
                    pass
    return list(by_dataset.values())


def break_gaps(rows: list[dict], max_gap_min: int = 5) -> list[dict]:
    """Insert a blank row wherever rows are over max_gap_min apart, so a line chart doesn't join separate runs."""
    out = []
    for r in rows:
        if out and parse(r["timestamp"]) - parse(out[-1]["timestamp"]) > timedelta(minutes=max_gap_min):
            out.append(dict.fromkeys(r) | {"timestamp": r["timestamp"]})
        out.append(r)
    return out


def history_frame(plans: list[dict]):
    """Stored plans -> one row each; $/day is None when the recommended option (or its price) is missing."""
    import pandas as pd

    def usd(p):
        o = next((o for o in p.get("options") or [] if o.get("strategy") == p.get("recommendation")), None)
        return o.get("usd_per_day") if o else None
    return pd.DataFrame([{"time": p["generated_at"], "peak rpm": p.get("peak_requests_per_min"),
                          "recommendation": p.get("recommendation"), "$/day": usd(p)} for p in plans])


def replay_text(replay_at: str | None) -> str | None:
    return f"Replay of recorded run ({replay_at[:10]})" if replay_at else None


def data_age_text(minutes: int | None) -> str:
    return "data age unknown" if minutes is None else f"newest metrics {duration(minutes)} old"


def _usd(x: float, digits: int = 2) -> str:
    return f"&#36;{x:,.{digits}f}"  # HTML entity: Streamlit markdown treats $..$ as LaTeX


def _rec(c3: dict) -> dict:
    return next(o for o in c3["options"] if o["strategy"] == c3["recommendation"])


def headline(c3: dict) -> str:
    """The answer, as the screen's h1: 'Scale out to 6 × t3.micro'."""
    o = _rec(c3)
    verb = "Scale out" if o["strategy"] == "scale_out" else "Scale up"
    return f"{verb} to {o['instances']} × {o['instance_type']}"


def sparse_note(n_forecast: int, n_actual: int) -> str | None:
    """Honest note for a chart with too few points to draw a line; None when the chart is dense enough."""
    if n_forecast >= 3 or n_actual >= 3:
        return None
    pts = lambda n, w: f"{n} {w}{'' if n == 1 else 's'}"
    return (f"This data has {pts(n_forecast, 'forecast point')} and {pts(n_actual, 'metric row')}, "
            "so the chart shows points rather than lines. Live data fills the next 24 h.")


def compare_html(c3: dict) -> str:
    """Subline built from the plan's numbers (planner's own `reason` text is shown as a note elsewhere)."""
    rec = _rec(c3)
    alt = next((o for o in c3["options"] if o is not rec), None)
    spof = "a single point of failure" if rec["single_point_of_failure"] else "no single point of failure"
    if alt is None:
        return f"{_usd(rec['usd_per_day'])}/day · {rec['expected_latency_ms']:,.0f} ms expected latency · {spof}"
    other = "scale up" if alt["strategy"] == "scale_up" else "scale out"
    return (f"{_usd(rec['usd_per_day'])}/day against {_usd(alt['usd_per_day'])}/day to {other} · "
            f"{rec['expected_latency_ms']:,.0f} ms expected latency against {alt['expected_latency_ms']:,.0f} ms · {spof}")


def kpi_html(c3: dict) -> str:
    """Five-cell KPI strip; money in bold, everything in tabular figures."""
    o, cur = _rec(c3), c3["current"]
    cells = [("Forecast peak", f"{c3['peak_requests_per_min']:,.0f}", "req/min"),
             ("Recommended", f"<b>{_usd(o['usd_per_day'])}</b>", "/day"),
             ("Current", _usd(cur["usd_per_hour"] * 24), f"/day · {cur['instances']} × {escape(cur['instance_type'])}"),
             ("Bandwidth at peak", f"{c3['bandwidth_mbps']:,.1f}", "Mbps"),
             ("Storage in 30 days", f"{c3['storage_gb_30d']:,.1f}", "GB")]
    return '<div class="kpis">' + "".join(
        f'<div class="kpi"><div class="kpi-label">{lab}</div><div class="kpi-value">{val}'
        f'<span class="unit"> {unit}</span></div></div>' for lab, val, unit in cells) + "</div>"


def runway_html(exhaustion_at: str | None, horizon_min: int, now: datetime, threshold: float) -> str:
    """Capacity runway: the next `horizon_min` minutes as a track, with a mark where CPU crosses the threshold."""
    hours = horizon_min / 60
    if not exhaustion_at:
        return (f'<div class="runway"><div class="track"><div class="fill" style="width:100%"></div></div>'
                f'<div class="runway-scale"><span>now</span><span>+{hours:g} h: no crossing</span></div></div>')
    left = (parse(exhaustion_at) - now).total_seconds() / 60
    pct = max(0.0, min(100.0, left / horizon_min * 100))
    when = parse(exhaustion_at).strftime("%H:%M UTC")
    label = f"{threshold:g}% CPU exceeded at {when}" if left < 0 else f"{threshold:g}% CPU · {when}"
    # keep the label inside the track: pinned to an end near the edges (and the end's own label dropped), centred elsewhere
    if pct < 15:
        pos, start, end = "left:0;transform:none", "", f"+{hours:g} h"
    elif pct > 85:
        pos, start, end = "right:0;left:auto;transform:none", "now", ""
    else:
        pos, start, end = f"left:{pct:.1f}%", "now", f"+{hours:g} h"
    return (f'<div class="runway"><div class="track"><div class="fill" style="width:{pct:.1f}%"></div>'
            f'<div class="mark" style="left:{pct:.1f}%"></div></div>'
            f'<div class="runway-scale"><span>{start}</span><span class="mark-label" style="{pos}">'
            f'{label}</span><span>{end}</span></div></div>')


def option_card_html(o: dict, recommended: bool) -> str:
    name = "Scale out" if o["strategy"] == "scale_out" else "Scale up"
    tag = '<span class="pill">Recommended</span>' if recommended else ""
    spof = "yes" if o["single_point_of_failure"] else "no"
    memory = "<dt>Sizing</dt><dd>limited by memory</dd>" if o.get("memory_constrained") else ""  # older plans lack the key
    return (f'<div class="opt{" opt-rec" if recommended else ""}"><div class="opt-head"><span class="opt-name">{name}</span>{tag}</div>'
            f'<div class="opt-size">{o["instances"]} × {escape(o["instance_type"])}</div>'
            f'<div class="opt-money"><b>{_usd(o["usd_per_day"])}</b><span class="unit"> /day</span></div>'
            f'<dl><dt>Hourly</dt><dd>{_usd(o["usd_per_hour"], 3)}</dd>'
            f'<dt>Expected latency</dt><dd>{o["expected_latency_ms"]:,.0f} ms</dd>'
            f'<dt>Single point of failure</dt><dd>{spof}</dd>{memory}</dl></div>')


def delta_text(c3: dict) -> str:
    cur = c3["current"]["usd_per_hour"] * 24
    rec = _rec(c3)
    diff = rec["usd_per_day"] - cur
    return (f"Recommended {rec['strategy'].replace('_', '-')} costs \\${rec['usd_per_day']:.2f}/day, "
            f"{'+' if diff >= 0 else '−'}\\${abs(diff):.2f}/day vs current ({c3['current']['instances']} × "
            f"{c3['current']['instance_type']}).")


FONTS = ('<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
         '<link href="https://fonts.googleapis.com/css2?family=Host+Grotesk:wght@400;500;600'
         '&family=Atkinson+Hyperlegible+Mono:wght@400;500;600&display=swap" rel="stylesheet">')
# st.markdown ends a style block at a blank line, so the stylesheet must stay free of them
CSS = f'{FONTS}<style>{Path(__file__).with_name("style.css").read_text()}</style>'

MARK_SVG = ('<svg class="mark" width="24" height="24" viewBox="0 0 22 22" aria-hidden="true"><path class="m-ink" d="M3 15a8 8 0 0 1 16 0" '
            'stroke-width="2.2" stroke-linecap="round"/><path class="m-cool" d="M11 15l4.5-5" '
            'stroke-width="2.2" stroke-linecap="round"/><circle class="m-dot" cx="11" cy="15" r="1.8"/></svg>')


# ---------- rendering ----------
def main():
    import pandas as pd
    import plotly.graph_objects as go
    import streamlit as st

    st.set_page_config(page_title="Capacity Oracle", layout="wide")
    st.markdown(CSS, unsafe_allow_html=True)

    def default_url() -> str:
        if os.environ.get("ORACLE_API_URL"):
            return os.environ["ORACLE_API_URL"]
        # touching st.secrets without a secrets file renders an error box, so check Streamlit's own paths first
        if not any(Path(p).exists() for p in st.get_option("secrets.files")):
            return ""
        try:
            return str(st.secrets.get("ORACLE_API_URL", "") or "")
        except Exception:  # noqa: BLE001 — malformed secrets must not take the dashboard down
            return ""

    @st.cache_data(ttl=60, show_spinner=False)
    def alive(url: str) -> bool:
        return api_alive(url)

    # top bar: mark + name + scope on the left; connection and refresh on the right
    brand, conn, refresh = st.columns([6, 1.3, 1], vertical_alignment="center")
    with conn, st.popover("Connection", use_container_width=True):
        offline = st.toggle("Offline mode", value=not alive(default_url()),
                            help="Call the service code directly instead of the API")
        url = st.text_input("API URL", default_url() or "http://localhost:8000", disabled=offline)
    with refresh:
        if st.button("Refresh", use_container_width=True):
            st.cache_data.clear()
    embedded = offline and bool(RECORDED)  # API down or not set: run the same code on the recorded AWS run
    scope = "recorded AWS run, in-process" if embedded else ("demo data" if offline else "ap-south-1 · live API")
    with brand:
        st.markdown(f'<div class="bar">{MARK_SVG}<span class="name">Capacity Oracle</span>'
                    f'<span class="scope">{scope}</span></div>', unsafe_allow_html=True)

    client = Client(None if offline else url, embedded=embedded)

    @st.cache_data(ttl=60, show_spinner=False)
    def get(kind: str, base: str | None, arg=None, emb: bool = False):
        c = Client(base, embedded=emb)
        return {"forecast": c.forecast, "plan": c.plan, "history": c.history, "recent": c.recent, "accuracy": c.accuracy}[kind](
            *([] if arg is None else [arg]))

    base = client.base_url
    now = datetime.now(UTC)
    try:
        with st.spinner("Loading forecast and plan…"):
            c2, src, quality = get("forecast", base, None, embedded)
            c3, _ = get("plan", base, None, embedded)
    except ApiError as e:
        if "no data yet" in str(e):  # an empty or all-idle window is a normal state, not a failure
            st.info("No data yet: the forecast window has no metrics with traffic. "
                    "Panels fill in after the next pipeline run with real data.")
        else:
            st.error(f"{e}. Check the URL or turn on Offline mode under Connection.")
        st.stop()

    try:
        actual = pd.DataFrame(get("recent", base, 24, embedded))
        actual_err = None
    except ApiError as e:
        actual, actual_err = pd.DataFrame(), e

    # 1. notices, then the title row: the answer is the h1, the reason is its subline
    if embedded:
        st.markdown(f'<span class="pill notice">{EMBEDDED_BADGE}</span>', unsafe_allow_html=True)
    elif offline:
        st.info("Demo data: live API not connected yet")
    if quality["confidence"] == "low":
        st.warning(low_confidence_text(len(actual) if not actual.empty else None,
                                       (c2.get("accuracy") or {}).get("mape_pct")))
    replay = replay_text(quality.get("replay_at"))
    clock = parse(quality["replay_at"]) if replay else now  # "updated N ago" below stays on the wall clock
    if replay:
        st.markdown(f'<span class="pill notice">{replay}</span>', unsafe_allow_html=True)
    dot = "low" if quality["confidence"] == "low" else ("live" if src == "live" else "")
    st.markdown(f'<div class="status"><span class="dot {dot}"></span>'
                f'{ {"sample": "Sample data", "embedded": "Recorded run"}.get(src, "Live")} · {age_text(c3.get("generated_at"), now)} · '
                f'{data_age_text(quality["data_age_minutes"])} · {escape(accuracy_text(c2))}</div>',
                unsafe_allow_html=True)
    st.markdown(f"<h1>{escape(headline(c3))}</h1><div class='reason'>{compare_html(c3)}</div>",
                unsafe_allow_html=True)

    # 2. the finding (countdown) and the capacity runway
    text, level = countdown(c2.get("exhaustion_at"), c2.get("cpu_threshold_pct", 70), clock)
    {"ok": st.success, "warning": st.warning, "critical": st.error}[level](text)
    st.markdown('<div class="summary">' + runway_html(c2.get("exhaustion_at"), c2.get("horizon_minutes", 1440), clock,
                c2.get("cpu_threshold_pct", 70)) + kpi_html(c3) + "</div>", unsafe_allow_html=True)

    # 3. forecast vs actual: forecast in the one hue, actual in ink, one y-axis per chart
    st.subheader("Forecast vs actual")
    if actual_err:
        st.info(f"Actual metrics unavailable: {actual_err}")
    fc = pd.DataFrame(c2["series"])

    def style(fig, height: int, label: str):
        fig.update_layout(height=height, margin={"l": 56, "r": 16, "t": 28, "b": 36}, hovermode="x unified",
                          paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                          font={"family": "Host Grotesk, system-ui, sans-serif", "size": 14, "color": MUTED},
                          legend={"orientation": "h", "y": 1.02, "x": 1, "xanchor": "right", "yanchor": "bottom",
                                  "font": {"color": INK, "size": 14}},
                          yaxis={"title": {"text": label, "standoff": 8}, "gridcolor": GRID, "zeroline": False,
                                 "automargin": True},
                          xaxis={"gridcolor": GRID, "showline": False, "automargin": True})

    def chart(col: str, label: str, band: bool, threshold: float | None = None, height: int = 230):
        fig = go.Figure()
        if band:
            fig.add_trace(go.Scatter(x=list(fc.timestamp) + list(fc.timestamp[::-1]),
                                     y=list(fc.upper) + list(fc.lower[::-1]), fill="toself",
                                     fillcolor=HUE_BAND, line={"width": 0}, name="forecast range", hoverinfo="skip"))
        if not actual.empty:
            rows = break_gaps(actual.to_dict("records"))
            fig.add_trace(go.Scatter(x=[r["timestamp"] for r in rows], y=[r[col] for r in rows], name="actual",
                                     mode="lines+markers", marker={"size": 3, "color": INK},  # lone rows stay visible
                                     line={"color": INK, "width": 2.5}))
        few = len(fc) < 3
        fig.add_trace(go.Scatter(x=fc.timestamp, y=fc[col], name="forecast", mode="lines+markers" if few else "lines",
                                 line={"color": HUE, "width": 3, "dash": "dash"}, marker={"size": 9, "color": HUE}))
        if threshold is not None:
            fig.add_hline(y=threshold, line={"color": LIMIT, "width": 1.5, "dash": "dash"},
                          annotation_text=f"{threshold:g}% limit", annotation_font_color=MUTED)
        style(fig, height, label)
        with st.container(border=True):
            st.plotly_chart(fig, use_container_width=True, theme=None, config={"displayModeBar": False})
            if note:
                st.caption(note)

    note = sparse_note(len(fc), len(actual))
    chart("requests_per_min", "requests / min", band=True, height=280)
    cpu_col, mem_col = st.columns(2)
    with cpu_col:
        chart("cpu_pct", "CPU %", band=False, threshold=c2.get("cpu_threshold_pct", 70))
    with mem_col:
        chart("mem_pct", "memory %", band=False, threshold=MEM_LIMIT_PCT)

    # real accuracy: each stored forecast against what the cluster actually did 1 h, 6 h and 24 h later
    st.subheader("Forecast vs what actually happened")
    try:
        scored = get("accuracy", base, 7, embedded)
    except ApiError as e:
        scored = None
        st.info(f"Forecast accuracy unavailable: {e}")
    horizons = (("error_pct_1h", "1 h ahead", HUE), ("error_pct_6h", "6 h ahead", INK), ("error_pct_24h", "24 h ahead", BASELINE))
    if scored is not None and not any(r[key] is not None for r in scored["rows"] for key, _, _ in horizons):
        st.caption(SCORING_PENDING.format(h=f"{scored['window_hours']:g}"))  # nothing scorable yet: one line, no box
    elif scored is not None:
        with st.container(border=True):
            fig = go.Figure([go.Scatter(x=[r["generated_at"] for r in scored["rows"]], y=[r[key] for r in scored["rows"]],
                                        name=name, mode="lines+markers", connectgaps=False,
                                        line={"color": color, "width": 2}, marker={"size": 5, "color": color})
                             for key, name, color in horizons])
            style(fig, 260, "forecast error %")
            st.plotly_chart(fig, use_container_width=True, theme=None, config={"displayModeBar": False})
            st.caption(f"Each forecast is refit on the last {scored['window_hours']} h of data. The error is the gap between "
                       "its prediction and the real cluster total 1 h, 6 h and 24 h after it was made.")

    # backtest summary: read-only view of forecasting/results/backtest/*.json, hidden if there are none
    backtests = backtest_table()
    if backtests:
        st.subheader("Backtest summary")
        with st.container(border=True):
            # tall enough for every row, so the table never opens scrolled with a sliver of a row under the header
            st.dataframe(pd.DataFrame(backtests), hide_index=True, use_container_width=True,
                         height=38 + 35 * len(backtests))
            st.caption(BACKTEST_CAPTION)

    # single held-out day per dataset (older model, offline), kept for the LSTM comparison; hidden without the file
    accuracy = accuracy_table()
    if accuracy:
        st.subheader(ACCURACY_TITLE)
        with st.container(border=True):
            fig = go.Figure([go.Bar(x=[r["dataset"] for r in accuracy], y=[r.get(key) for r in accuracy], name=name,
                                    marker_color=color) for key, name, color in ACCURACY_MODELS])
            fig.update_layout(barmode="group")
            style(fig, 260, "MAPE % (lower is better)")
            st.plotly_chart(fig, use_container_width=True, theme=None, config={"displayModeBar": False})
            st.dataframe(pd.DataFrame([{"Dataset": r["dataset"], **{name: f"{r[key]:.2f}" if key in r else "—" for key, name, _ in ACCURACY_MODELS}}
                                       for r in accuracy]), hide_index=True, use_container_width=True)
            st.caption(ACCURACY_CAPTION)

    # 4. options
    def cards(plan: dict):
        st.markdown('<div class="opts">' + "".join(
            option_card_html(o, o["strategy"] == plan["recommendation"]) for o in plan["options"]) + "</div>",
            unsafe_allow_html=True)

    st.subheader(f"Options for peak {c3['peak_requests_per_min']:,.0f} req/min")
    cards(c3)
    cur = c3["current"]
    note = f' · Planner note: {escape(c3["reason"])}' if c3.get("reason") else ""
    st.markdown(f'<div class="foot">Current setup: {cur["instances"]} × {escape(cur["instance_type"])} at '
                f'{_usd(cur["usd_per_hour"], 4)}/h{note.replace("$", "&#36;")}</div>', unsafe_allow_html=True)

    # 5. what-if
    st.subheader("What-if")
    with st.form("whatif"):
        rpm = st.number_input("Expected requests / min", 1, 1_000_000, 5000, step=500)
        go_ = st.form_submit_button("Plan for this load")
    if go_:
        try:
            with st.spinner("Planning…"):
                w = client.whatif(int(rpm))
            cards(w)
            st.write(delta_text(w))
        except ApiError as e:
            st.error(str(e))

    # 6. history
    st.subheader("History (7 days)")
    try:
        hist = get("history", base, 7, embedded)
    except ApiError as e:
        hist = []
        st.info(f"History unavailable: {e}")
    if not hist:
        st.info("No stored plans yet. Plans appear here after each pipeline run.")
    else:
        h = history_frame(hist)
        fig = go.Figure(go.Scatter(x=h["time"], y=h["$/day"], mode="lines+markers", connectgaps=False,
                                   line={"color": HUE, "width": 2}, marker={"size": 8, "color": HUE},
                                   name="recommended $/day"))
        style(fig, 220, "recommended $/day")
        fig.update_layout(showlegend=False)
        if h["time"].nunique() == 1:  # one plan: plotly would zoom to milliseconds, so show the day around it
            t = pd.Timestamp(h["time"].iloc[0])
            fig.update_xaxes(range=[t - pd.Timedelta(hours=12), t + pd.Timedelta(hours=12)], tickformat="%b %d, %H:%M")
        with st.container(border=True):
            st.plotly_chart(fig, use_container_width=True, theme=None, config={"displayModeBar": False})
        st.dataframe(h.assign(**{"$/day": [f"{v:.2f}" if pd.notna(v) else "—" for v in h["$/day"]]}),
                     hide_index=True, use_container_width=True,
                     column_config={"peak rpm": st.column_config.NumberColumn(format="%d")})


if __name__ == "__main__":
    main()
