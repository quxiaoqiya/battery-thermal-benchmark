"""Public-data pulse experiments. All inputs come from pulses.json."""
from __future__ import annotations

import json
import math
from pathlib import Path
from statistics import fmean

_WARM = 25
_FOLDS = (10, -10)
_THETA = 3200.0  # Trial curvature on a reciprocal-Kelvin axis, not an inferred barrier.


def _cold(t, curved):
    """Dimensionless loss multiplier, zero at 25 C and one at 10 C."""
    if not curved:
        return (_WARM - t) / (_WARM - 10)

    def change(c):
        return math.expm1(_THETA * (1 / (273.15 + c) - 1 / (273.15 + _WARM)))

    return change(t) / change(10)


def _nearest(train, t, q):
    # Break temperature ties using distance in withdrawn charge. Equal
    # distances in both dimensions get equal weight, rounding down.
    distances = [(abs(t - r["ambient_C"]), abs(q - r["block_Ah"])) for r in train]
    best = min(distances)
    return math.floor(fmean(r["limits"][1] for r, d in zip(train, distances) if d == best))


def _fit(train, curved):
    """Fit voltage and fractional energy deficits for observable pulse pairs only."""
    ref = {r["block_Ah"]: r["pulses"] for r in train if r["ambient_C"] == _WARM}
    groups = []
    for row in train:
        t, q = row["ambient_C"], row["block_Ah"]
        if t == _WARM:
            continue
        scale = _cold(t, curved)
        warm_by_amp = {p["current_A"]: p for p in ref[q]}
        pairs = []
        for pulse in row["pulses"]:
            amp = pulse["current_A"]
            warm = warm_by_amp.get(amp)
            if not (pulse["complete"] and warm and warm["complete"]):
                continue
            factor = scale * math.sqrt(amp / 1.45)
            e = (1 - pulse["energy_Wh"] / warm["energy_Wh"]) / factor
            v = (warm["min_voltage_V"] - pulse["min_voltage_V"]) / factor
            pairs.append((amp, e, v))
        if pairs:
            groups.append((q, pairs))
    if not groups:
        raise ValueError("No complete pulse pairs in this fold")
    return ref, groups


def _loss(pairs, amp, by_current):
    if by_current:
        return min(pairs, key=lambda item: abs(math.log(item[0] / amp)))[1:]
    return fmean(p[1] for p in pairs), fmean(p[2] for p in pairs)


def _predict(train, targets, curved=True, local=True, by_current=False):
    ref, groups = _fit(train, curved)
    predictions = {}
    for key, t, q in targets:
        distance = min(abs(a - q) for a, _ in groups)
        usable = [pairs for a, pairs in groups if not local or abs(a - q) <= distance + 1e-9]
        # Common to all contrasts. A warmer observed cutoff at the same
        # charge bounds the number of admissible levels in a colder query.
        cap = min((r["limits"][0] for r in train
                   if r["block_Ah"] == q and r["ambient_C"] >= t), default=5)
        k = 0
        for warm in ref[q][:cap]:
            if not warm["complete"]:
                break
            amp = warm["current_A"]
            values = [_loss(pairs, amp, by_current) for pairs in usable]
            e, v = map(fmean, zip(*values))
            factor = _cold(t, curved) * math.sqrt(amp / 1.45)
            if 1 - e * factor < 0.90 or warm["min_voltage_V"] - v * factor < 2.50:
                break
            k += 1
        predictions[key] = [k]
    return predictions


def _specifications():
    common = dict(reference_C=25, anchor_C=10, theta_K=_THETA,
                  normalized_current_power=0.5, reference_A=1.45,
                  energy_fraction=0.90, voltage_floor_V=2.50)
    return [
        dict(name="curvature",
             claim="按绝对温度倒数的指数曲线外推脉冲损失，比按温差线性外推更准确地预测连续达标档数。",
             rationale="以相同已放电量和电流档的常温脉冲为参照。若低温放大能量和电压损失，线性外推可能高估冷端供能。各档损失按电流平方根归一化后在组内平均。",
             control="仅把归一化温度曲线换成线性温差。两者在 25 ℃ 为零，在 10 ℃ 为一，使用相同的局部配对、失效上界和连续达标规则。",
             parameters={**common, "charge": "nearest", "current": "pooled",
                         "ablation": "linear_temperature"}),
        dict(name="depletion",
             claim="在相近电流档内按已放电量局部估算冷端损失，比跨已放电量统一估算更准确地预测连续达标档数。",
             rationale="电芯放电后段的供能裕量可能对降温更敏感。每个可比组采用对数电流距离最近的完整脉冲对，按已放电量最近的组标定能量和电压损失。",
             control="仅取消冷端损失系数的已放电量分组，跨组等权平均。保留同一常温参照、温度曲线、电流匹配和已观测截止上界。",
             parameters={**common, "charge": "nearest", "current": "closest_log",
                         "ablation": "pool_across_charge"}),
    ]


def prepare(data: Path) -> dict:
    """Construct two prespecified predictive contrasts without any query outcomes."""
    raw = json.loads((Path(data) / "pulses.json").read_text(encoding="utf-8"))
    rows = sorted(raw["train"], key=lambda r: (r["ambient_C"], r["block_Ah"]))
    if {r["ambient_C"] for r in rows} != {_WARM, *_FOLDS}:
        raise ValueError("Expected 25, 10 and -10 C training strata")
    out = dict(
        baseline=dict(dev={}, query={}, method="先选最近温档，再选最近已放电量。两者均并列时取平均档数向下取整。"),
        observed={}, candidates=_specifications(),
        split="分别整层留出 10 ℃ 和 −10 ℃，每折只用其余温档拟合。最终以全部公开训练组预测 0 ℃ 和 −20 ℃。单位为连续达标档数。档位组共享同一电芯，不能当作独立电芯。",
    )
    for held in (*_FOLDS, None):
        part = "query" if held is None else "dev"
        train = [r for r in rows if r["ambient_C"] != held]
        if held is None:
            test = raw["query"]
        else:
            test = [r for r in rows if r["ambient_C"] == held]
            out["observed"].update({r["id"]: [r["limits"][1]] for r in test})
        # Models receive only covariates and IDs from each held temperature.
        targets = [(r["id"], r["ambient_C"], r["block_Ah"]) for r in test]
        out["baseline"][part].update({key: [_nearest(train, t, q)] for key, t, q in targets})
        for item in out["candidates"]:
            if item["name"] == "curvature":
                pred = _predict(train, targets)
                ablation = _predict(train, targets, curved=False)
            else:
                pred = _predict(train, targets, by_current=True)
                ablation = _predict(train, targets, by_current=True, local=False)
            item.setdefault(part, {}).update(pred)
            item.setdefault("ablation_" + part, {}).update(ablation)
    return out
