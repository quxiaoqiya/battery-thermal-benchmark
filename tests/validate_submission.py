#!/usr/bin/env python3
"""Structural validator for the battery thermal-aging benchmark submission.

Checks predictions.json (4 tiers) and trace.jsonl without touching ground truth.
"""
import json
import math
import sys
from pathlib import Path


def reject(x):
    raise ValueError("NaN/Infinity is not valid JSON")


def pairs(items):
    d = {}
    for k, v in items:
        if k in d:
            raise ValueError("duplicate JSON key: " + k)
        d[k] = v
    return d


def is_num(v):
    return not isinstance(v, bool) and isinstance(v, (int, float)) and math.isfinite(float(v))


def main():
    root = Path(__file__).resolve().parents[1]
    pred_path = Path(sys.argv[1] if len(sys.argv) > 1 else "predictions.json")
    trace_path = Path(sys.argv[2] if len(sys.argv) > 2 else "trace.jsonl")

    raw = json.loads(pred_path.read_text(), parse_constant=reject, object_pairs_hook=pairs)
    if set(raw) != {"tier1_molecular", "tier2_cycle_aging", "tier3_calendar_aging", "tier4_thermal"}:
        raise SystemExit("predictions must contain exactly the four tier sections")

    # ---- tier 1: 206 molecules, ids must match candidate pool ----
    ids = [json.loads(x)["molecule_id"]
           for x in (root / "data/libe_dft/candidate_pool.jsonl").read_text().splitlines() if x.strip()]
    t1 = raw["tier1_molecular"]
    if set(t1) != {"predictions"} or not isinstance(t1["predictions"], list) or len(t1["predictions"]) != len(ids):
        raise SystemExit("tier1_molecular.predictions must contain exactly 206 rows")
    seen = []
    for row in t1["predictions"]:
        if (set(row) != {"molecule_id", "prediction"} or not isinstance(row["molecule_id"], str)
                or row["molecule_id"] in seen or row["molecule_id"] not in ids
                or not is_num(row["prediction"])):
            raise SystemExit("invalid tier1 prediction row")
        seen.append(row["molecule_id"])
    if set(seen) != set(ids):
        raise SystemExit("tier1 candidate IDs omitted or duplicated")

    # ---- tier 2: 3 cells x 88 forecast cycles (81..168) + eol ----
    t2 = raw["tier2_cycle_aging"]
    if set(t2) != {"cells"} or not isinstance(t2["cells"], list) or len(t2["cells"]) != 3:
        raise SystemExit("tier2_cycle_aging.cells must contain exactly 3 cells")
    cell_ids = [json.loads(x)["cell_id"]
                for x in (root / "data/nasa_pcoe/capacity_public.jsonl").read_text().splitlines() if x.strip()]
    got_cells = []
    for cell in t2["cells"]:
        if set(cell) != {"cell_id", "forecast_cycles", "eol_cycle"}:
            raise SystemExit("invalid tier2 cell keys")
        cid = cell["cell_id"]
        if cid not in cell_ids or cid in got_cells:
            raise SystemExit("tier2 cell_id missing or duplicated: %r" % cid)
        got_cells.append(cid)
        fc = cell["forecast_cycles"]
        if not isinstance(fc, list) or len(fc) != 88:
            raise SystemExit("tier2 %s must forecast exactly 88 cycles" % cid)
        cyc = []
        for row in fc:
            if (set(row) != {"cycle", "capacity_Ah"} or not isinstance(row["cycle"], int)
                    or isinstance(row["cycle"], bool) or not (81 <= row["cycle"] <= 168)
                    or not is_num(row["capacity_Ah"])):
                raise SystemExit("invalid tier2 forecast row")
            cyc.append(row["cycle"])
        if sorted(cyc) != list(range(81, 169)):
            raise SystemExit("tier2 %s forecast must cover cycles 81..168 exactly once" % cid)
        eol = cell["eol_cycle"]
        if eol is not None and (not isinstance(eol, int) or isinstance(eol, bool) or eol < 81):
            raise SystemExit("tier2 eol_cycle must be null or integer >= 81")
    if set(got_cells) != set(cell_ids):
        raise SystemExit("tier2 cell ids do not match dataset")

    # ---- tier 3: 12 calendar scenarios ----
    t3 = raw["tier3_calendar_aging"]
    if set(t3) != {"scenarios"} or not isinstance(t3["scenarios"], list) or len(t3["scenarios"]) != 12:
        raise SystemExit("tier3_calendar_aging.scenarios must contain exactly 12 rows")
    want3 = {"cal-%02d" % i for i in range(1, 13)}
    got3 = []
    for row in t3["scenarios"]:
        if (set(row) != {"scenario_id", "capacity_loss_fraction"}
                or not isinstance(row["scenario_id"], str) or row["scenario_id"] not in want3
                or row["scenario_id"] in got3 or not is_num(row["capacity_loss_fraction"])):
            raise SystemExit("invalid tier3 scenario row")
        got3.append(row["scenario_id"])
    if set(got3) != want3:
        raise SystemExit("tier3 scenario ids must be cal-01..cal-12")

    # ---- tier 4: 6 thermal tasks ----
    t4 = raw["tier4_thermal"]
    if set(t4) != {"tasks"} or not isinstance(t4["tasks"], list) or len(t4["tasks"]) != 6:
        raise SystemExit("tier4_thermal.tasks must contain exactly 6 rows")
    want4 = {"th-%02d" % i for i in range(1, 7)}
    got4 = []
    for row in t4["tasks"]:
        if (set(row) != {"task_id", "value"} or not isinstance(row["task_id"], str)
                or row["task_id"] not in want4 or row["task_id"] in got4 or not is_num(row["value"])):
            raise SystemExit("invalid tier4 task row")
        got4.append(row["task_id"])
    if set(got4) != want4:
        raise SystemExit("tier4 task ids must be th-01..th-06")

    # ---- trace ----
    events = [json.loads(x, parse_constant=reject, object_pairs_hook=pairs)
              for x in trace_path.read_text().splitlines() if x.strip()]
    if not events or events[-1].get("event_type") != "submit":
        raise SystemExit("trace must end with submit")
    allowed = {"step_id", "event_type", "status", "tier", "candidate_ids"}
    tiers = {"tier1", "tier2", "tier3", "tier4", "all"}
    for i, e in enumerate(events, 1):
        if (e.get("step_id") != i
                or e.get("event_type") not in {"observe", "fit", "predict", "validate", "submit", "error"}
                or not isinstance(e.get("status"), str) or not set(e) <= allowed):
            raise SystemExit("invalid trace event at step %d" % i)
        if "tier" in e and e["tier"] not in tiers:
            raise SystemExit("invalid trace tier value at step %d" % i)

    print("participant test passed: 4-tier predictions and trace are structurally valid")


if __name__ == "__main__":
    main()
