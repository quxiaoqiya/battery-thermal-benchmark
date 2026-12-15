"""Rolling, one-interval-ahead forecasts of relative resting gauge pressure."""
from math import isfinite
from pathlib import Path
from statistics import fmean

CELLS = ("GP7", "GP8", "GP11")
CYCLES = (20, 40, 60, 80)


def _read(text):
    """Read only the four published RPTs for each of the three cells."""
    rows = {cell: {} for cell in CELLS}
    for line in text.splitlines():
        fields = [s.strip() for s in line.strip().strip("|").split("|")]
        if fields[0] not in rows:
            continue
        if len(fields) != 5:
            raise ValueError("Malformed public aging row")
        cell, cycle, q, r, p = fields
        cycle = int(cycle)
        if cycle not in CYCLES or cycle in rows[cell]:
            raise ValueError("Unexpected or duplicate aging cycle")
        q, r, p = float(q), float(r), float(p)
        if not all(map(isfinite, (q, r, p))) or min(q, r) <= 0 or (cycle == 20 and p != 0):
            raise ValueError("Invalid aging measurement or reference")
        rows[cell][cycle] = (q, r, p)
    if any(set(series) != set(CYCLES) for series in rows.values()):
        raise ValueError("Incomplete public aging panel")
    return rows


def _pool(values, cell):
    """Give half the weight to the target cell and half to its two peers."""
    return 0.5 * values[cell] + 0.5 * fmean(values[c] for c in CELLS if c != cell)


def _forecast(history):
    # The function receives only pre-origin tuples, in chronological order.
    rates, slopes, progress, params = {}, {}, {}, {}
    for cell, series in history.items():
        q0, r0, p0 = series[0]
        x = [50.0 * ((1 - q / q0) + (r / r0 - 1)) for q, r, _ in series]
        if x[-1] <= 1e-8:
            raise ValueError("Insufficient electrical drift for a secant slope")
        dp = series[-1][2] - p0
        rates[cell] = dp / (len(series) - 1)
        slopes[cell] = dp / x[-1]
        progress[cell] = x[-1] - x[-2]
        params[cell] = {
            "last_dp_pp": series[-1][2] - series[-2][2],
            "mean_dp_pp": rates[cell], "dp_per_x": slopes[cell],
            "last_dx_pp": progress[cell],
        }
    out = {}
    for cell, series in history.items():
        p = series[-1][2]
        out[cell] = {
            "hold": p,
            "recent": p + params[cell]["last_dp_pp"],
            "long": p + rates[cell],
            "pooled": p + _pool(rates, cell),
            "electrical": p + progress[cell] * _pool(slopes, cell),
        }
    return out, params


def prepare(data: Path) -> dict:
    rows = _read((Path(data).parents[1] / "instruction.md").read_text(encoding="utf-8"))
    predictions, fits = {}, {}
    for target in (60, 80, 100):
        available = [t for t in CYCLES if t < target]
        prefix = {c: [rows[c][t] for t in available] for c in CELLS}
        predictions[target], fits[str(target)] = _forecast(prefix)

    def panel(method, targets):
        return {c: [predictions[t][c][method] for t in targets] for c in CELLS}

    def paired(name, method, ablation, claim, rationale, control, fields):
        return {
            "name": name,
            "claim": claim,
            "rationale": rationale,
            "control": control,
            "dev": panel(method, (60, 80)),
            "query": panel(method, (100,)),
            "ablation_dev": panel(ablation, (60, 80)),
            "ablation_query": panel(ablation, (100,)),
            "parameters": {
                "own_weight": 1.0 if method == "long" else 0.5,
                "by_target_cycle": {
                    t: {c: {k: fit[k] for k in fields} for c, fit in cells.items()}
                    for t, cells in fits.items()
                },
            },
        }

    initial = [rows[c][40][2] - rows[c][20][2] for c in CELLS]
    evidence = f"首个间隔三芯表压变化增量为 {min(initial):.2f} 至 {max(initial):.2f} 个百分点。"
    return {
        "baseline": {
            "dev": panel("hold", (60, 80)), "query": panel("hold", (100,)),
            "method": "保持同芯最近一次相对第 20 周期的静置表压变化 p，单位为百分点。",
        },
        "observed": {c: [rows[c][t][2] for t in (60, 80)] for c in CELLS},
        "split": (
            "每芯依次预测第 60、80 周期，再外推第 100 周期。每次只用三芯截至目标前 20 "
            "周期的公开记录。按芯配对，两个开发时点共享历史。p 是表压相对变化，不能推断产气量或失控风险。"
        ),
        "candidates": [
            paired(
                "pressure_history", "long", "recent",
                "同芯历次增量的平均值比持平或只沿用最近增量更准确地预测下一次静置表压变化。",
                "短期波动可能掩盖持续漂移。以第 20 周期至当前的端点差除以已过间隔数，再加到当前 p。",
                "去掉跨间隔平均，直接延续最近一次同芯增量。第 60 周期只有一个既往间隔，两种方法重合。",
                ("mean_dp_pp", "last_dp_pp"),
            ),
            paired(
                "pressure_pool", "pooled", "long",
                "参考同协议另外两枚电芯的平均漂移，比持平或仅依据本芯历史更准确。",
                evidence + "若存在共同趋势，让同芯平均增量占一半，另外两芯各占四分之一。",
                "保留相同历史长度，去掉跨芯信息，仅沿用本芯的平均增量。",
                ("mean_dp_pp",),
            ),
            paired(
                "pressure_electrical", "electrical", "pooled",
                "用容量和脉冲电阻的相对变化衡量进度，比持平或等周期漂移更准确地预测静置表压变化。",
                "令 x 为相对第 20 周期的容量损失百分数与电阻增幅百分数的平均。"
                "用各芯迄今的 Δp/Δx 估计斜率，本芯占一半，另两芯各占四分之一。"
                "将合并斜率乘以本芯最近一次 Δx，加到当前 p。该假设只检验增量预测能力。",
                "保持跨芯权重和起点，替换 x 为等间隔周期计数，按合并的每间隔平均增量外推。",
                ("dp_per_x", "last_dx_pp", "mean_dp_pp"),
            ),
        ],
    }
