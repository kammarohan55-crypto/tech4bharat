"""F17 protocol v3, part B: decision backtest at each crop's own costs and storage limits, rules (a) and (b), gates."""

import lightgbm  # noqa: F401
import json
import sys

import pandas as pd

from maaru.holdsell import REPORTS
from maaru.holdsell import evaluate as E
from maaru.holdsell import gates as G
from maaru.holdsell import run as R
from maaru.holdsell.decision_v3 import seasonal_rule_backtest
from maaru.holdsell.storage_rules import storage_rules

final = REPORTS / sys.argv[1]
rows = R.feature_rows()
key = ["crop", "issue", "h"]
pred = R.first_mondays(pd.read_parquet(final / "predictions.parquet")).merge(
    rows[[*key, "base_log", "vol13"]], on=key, how="left")
b1 = E.walk_forward(rows, E.fp_b1)
storage = storage_rules()
costs = G.central_costs_by_crop(sorted(pred["crop"].unique()))
bt_a = G.decision_backtest(pred, R.first_mondays(b1).merge(rows[key], on=key), G.central_costs(),
                           costs_by_crop=costs, storage=storage)
bt_b = seasonal_rule_backtest(b1, rows, costs, storage)
dg_a, dg_b = G.decision_gates(bt_a), G.decision_gates(bt_b)
bt_a.to_csv(final / "decision_backtest_rule_a.csv", index=False)
bt_b.to_csv(final / "decision_backtest_rule_b.csv", index=False)
fg = pd.read_csv(final / "forecast_gates.csv")
status, rules = {}, {}
for crop, g in fg.groupby("crop"):
    a_ok = dg_a.get(crop, {}).get("D1", False)
    b_ok = dg_b.get(crop, {}).get("D1", False)
    rules[crop] = "a" if a_ok else ("b" if b_ok else None)
    status[crop] = {}
    for _, r in g.iterrows():
        h = int(r["h"])
        ok = (a_ok and bool(r["F1"]) and bool(r["F2"])) or (not a_ok and b_ok)
        status[crop][str(h)] = "enabled" if ok else "research"
(final / "gates.json").write_text(json.dumps(status, indent=1), "utf-8")
(final / "rules.json").write_text(json.dumps(rules, indent=1), "utf-8")
rows_out = [{"crop": c, "rule": rl, **{f"a_{k}": v for k, v in dg_a.get(c, {}).items()},
             **{f"b_{k}": v for k, v in dg_b.get(c, {}).items()}} for c, rl in rules.items()]
pd.DataFrame(rows_out).to_csv(final / "decision_gates_v3.csv", index=False)
(REPORTS / "LATEST_GATES").write_text(final.name, "utf-8")
cols = ["episodes", "holds", "mean_gain_pct", "ci90_low_pct", "false_hold_rate", "D1"]
print("rule (a) P10 hold, crop costs:")
print(pd.DataFrame(dg_a).T[cols].round(2).to_string())
print("rule (b) seasonal median, crop costs:")
print(pd.DataFrame(dg_b).T[cols].round(2).to_string())
print("enabled:", {c: [h for h, s in v.items() if s == "enabled"] for c, v in status.items() if any(s == "enabled" for s in v.values())})
