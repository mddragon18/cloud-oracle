"""Streamlit Cloud check: run from the repo root in a venv with ONLY service/dashboard/requirements.txt.

    python service/dashboard/check_cloud.py

Renders the dashboard with AppTest (no ORACLE_API_URL, no secrets) and asserts it falls back to embedded mode
(the recorded AWS run, processed in-process), every panel shows, the honesty badges and banner are on, there are
no error boxes or exceptions, and the what-if form works.
"""
import os
import re
import sys

from streamlit.testing.v1 import AppTest

os.environ.pop("ORACLE_API_URL", None)
for mod in ("fastapi", "boto3", "matplotlib"):
    sys.modules[mod] = None  # make any import of these fail loudly: Cloud won't have them

at = AppTest.from_file("service/dashboard/app.py", default_timeout=60).run()
assert not at.exception, at.exception
assert not at.error, [e.value for e in at.error]
assert at.toggle[0].value is True, "should start in offline mode"
md = " ".join(m.value for m in at.markdown)
assert "Cloud backend offline: running the same code on recorded AWS data" in md, "missing embedded badge"
# newest recorded run: Nov 24-27 (idle tail after 01:57Z excluded) -> ARIMA first hour, then same time yesterday
assert "Replay of recorded run (2026-11-27)" in md and "Recorded run" in md
assert not any("Low confidence" in w.value for w in at.warning), "the 3-day run forecasts with normal confidence"
label = re.search(r"arima\+seasonal-naive · MAPE ([0-9.]+)% \(last 24 h\)", md)
assert label and float(label.group(1)) < 5, "expected the stitched model with a low held-out MAPE (1.1% locally)"
sub = " ".join(s.value for s in at.subheader)
for panel in ("Forecast vs actual", "Forecast vs what actually happened", "Model accuracy (offline evaluation)", "Backtest summary", "Options for peak", "What-if", "History (7 days)"):
    assert panel in sub, f"missing panel {panel!r}"
peak = re.search(r"Options for peak ([0-9,]+) req/min", sub)
assert "<h1>Scale " in md and "Recommended" in md and peak, "missing options heading"
assert 100 <= int(peak.group(1).replace(",", "")) <= 160, f"peak {peak.group(1)} outside the run's day level (126 locally)"
assert len(at.get("plotly_chart")) >= 3, "expected rpm, CPU and memory charts"
countdown = [x.value for x in (*at.success, *at.warning, *at.error) if "CPU" in x.value or "exhaustion" in x.value]
assert countdown, "missing exhaustion countdown"

at.number_input[0].set_value(500).run()
next(b for b in at.button if b.label == "Plan for this load").click().run()
assert not at.exception, at.exception
assert any("vs current" in m.value for m in at.markdown), "what-if result missing"
print("cloud check OK:", len(at.subheader), "panels,", "countdown =", countdown[0])
