"""Investigate pre-load case-temperature minima using public soak records only."""
from pathlib import Path

import numpy as np

# Fixed before comparing any candidates. Unit of time inside the filter is one second.
_CUTOFF = 60  # last one-based development fit minute
_TAU = np.unique(np.r_[np.arange(90., 605., 5.), 720., 900., 1200., 1800., 2400., 3600.])
_FLAT = 5  # consecutive full chamber minutes at nominal set point


def _windows(path: Path, training=False):
    with np.load(path, allow_pickle=False) as z:
        end = int(np.flatnonzero(z['p'] >= 6.)[0] // 600) * 600
        air = np.asarray(z['air'][600:end], dtype=float).reshape(-1, 600)
        shell = z['temp']
        init = float(shell[599])
        if not training and shell.shape != (600,):
            raise ValueError('Query requires exactly one visible shell minute')
        temp = shell[600:end].reshape(-1, 600) if training else None
    if not np.isfinite(air).all() or not np.isfinite(init) or len(air) < 1:
        raise ValueError('Invalid pre-load inputs')
    # Consecutive minutes at the set point. Do not count earlier brief crossings.
    idx = np.arange(1, len(air) + 1)
    plateau = np.all(air == -20., axis=1)
    age = idx - np.maximum.accumulate(np.where(plateau, 0, idx))
    return air.reshape(-1, 10).mean(axis=1), init, age, temp


def _simulate(air, init, tau):
    """Exact one-second update for piecewise-constant chamber input.

    Work in deviations about the chamber set point to keep a stationary set
    point from acquiring a spurious sign due to roundoff.
    """
    tau = np.asarray(tau, dtype=float).reshape(-1, 1)
    decay = np.exp(-np.arange(1, len(air) + 1, dtype=float) / tau)
    source = (-np.expm1(-1 / tau)) * ((air + 20.) / decay)
    states = -20. + decay * (init + 20. + np.cumsum(source, axis=1))
    return states.reshape(len(tau), -1, 60)


def _fit(w, n):
    air, init, age, temp = w
    if n > len(temp) or not np.isfinite(temp[:n]).all():
        raise ValueError('Invalid development target')
    # Fit thermal filters to minute means. Predict the scoring target by
    # taking minima of simulated states, never by looking up validation labels.
    states = _simulate(air[:n * 60], init, _TAU)
    errors = states.mean(axis=2) - temp[:n].mean(axis=1)
    i = int(np.argmin((errors ** 2).mean(axis=1)))
    # Profile a convex mixture of two independently filtered responses.
    # For each pair the least-squares coefficient is available in closed form.
    fast, slow = np.triu_indices(len(_TAU), k=1)
    delta = errors[slow] - errors[fast]
    denom = np.sum(delta ** 2, axis=1)
    weight = np.clip(-np.sum(errors[fast] * delta, axis=1) / np.maximum(denom, 1e-15), 0., 1.)
    j = int(np.argmin(np.mean((errors[fast] + weight[:, None] * delta) ** 2, axis=1)))
    # The observed minimum can drift despite a quantized chamber plateau.
    # Fit only the residual of the one-scale model in stable training minutes.
    stable = age[:n] >= _FLAT
    x = age[:n][stable].astype(float)
    if x.size < 3:
        raise ValueError('At least three stable minutes needed to estimate drift')
    y = (temp[:n].min(axis=1) - states[i].min(axis=1))[stable]
    mx, my = float(x.mean()), float(y.mean())
    slope = float(np.sum((x - mx) * (y - my)) / np.sum((x - mx) ** 2))
    return dict(tau_s=float(_TAU[i]), tau_fast_s=float(_TAU[fast[j]]),
                tau_slow_s=float(_TAU[slow[j]]), slow_weight=float(weight[j]),
                plateau_center_min=mx, plateau_mean_residual_C=my,
                drift_C_per_min=slope, plateau_train_n=int(x.size))


def _predict(w, fit):
    air, init, age, _ = w
    base, fast, slow = _simulate(air, init, [fit['tau_s'], fit['tau_fast_s'], fit['tau_slow_s']])
    b = base.min(axis=1)
    wt = fit['slow_weight']
    gate = np.minimum(age / _FLAT, 1.)
    offset = fit['plateau_mean_residual_C']
    trend = fit['drift_C_per_min'] * (age - fit['plateau_center_min'])
    return {'single': b, 'constant': b + gate * offset,
            'drift': b + gate * (offset + trend),
            'dual': ((1. - wt) * fast + wt * slow).min(axis=1)}


def prepare(data: Path) -> dict:
    """Generate two testable hypotheses and their matched controls."""
    train = _windows(data / 'soak_1.npz', training=True)
    # Minute 1 is the initial condition. Rows 0..58 correspond to minutes 2..60.
    n = _CUTOFF - 1
    if len(train[2]) <= n:
        raise ValueError('Insufficient development evaluation minutes')
    dev_fit = _fit(train, n)
    dev = _predict(train, dev_fit)
    y = train[3][n:].min(axis=1)
    full_fit = _fit(train, len(train[2]))
    query = {key: _predict(_windows(data / (key + '.npz')), full_fit)
             for key in ('soak_2', 'soak_3')}

    def predictions(model):
        return {'dev': {'soak_1': dev[model][n:].tolist()},
                'query': {key: row[model].tolist() for key, row in query.items()}}

    def candidate(model, control, fields, name, claim, rationale, description):
        ablation = predictions(control)
        return {'name': name, 'claim': claim, 'rationale': rationale,
                'control': description, **predictions(model),
                'ablation_dev': ablation['dev'], 'ablation_query': ablation['query'],
                'parameters': {stage: {k: fit[k] for k in fields}
                               for stage, fit in [('development', dev_fit), ('refit', full_fit)]}}

    drift = candidate('drift', 'constant',
                      ('tau_s', 'plateau_center_min', 'plateau_mean_residual_C',
                       'drift_C_per_min', 'plateau_train_n'), 'plateau_drift',
                      '温箱读数稳定后，按平台持续时间修正残差可改善带载前最低壳温预测。',
                      '连续整分钟温箱读数均为 −20 °C 时，壳温仍可能缓慢漂移。'
                      '用训练段自第 5 个平台分钟起的残差拟合线性趋势，前 5 分钟渐入。'
                      '该趋势不能区分传感器偏差、环境量化和未建模的热交换。',
                      '保留平台均值修正和相同的渐入权重，将残差斜率置零。')
    dual = candidate('dual', 'single', ('tau_s', 'tau_fast_s', 'tau_slow_s', 'slow_weight'),
                     'dual_lag',
                     '快慢两个热响应的凸组合能比单一时间常数更准确地预测带载前最低壳温。',
                     '快速冷却与缓慢接近平衡可能具有不同时间尺度。'
                     '两支响应共用首分钟末壳温和温箱输入，按训练分钟平均壳温拟合。'
                     '快慢支路不对应已独立测量的内部测点。',
                     '在同一时间常数网格上重新拟合单支响应，使用相同的均方误差目标。')
    baseline = predictions('single')
    baseline['method'] = ('以首分钟末壳温为初值，用温箱逐秒均温递推一阶热滞后模型。'
                          '按分钟均温最小二乘选时间常数，输出模拟的每分钟最低壳温。'
                          f"开发段 τ={dev_fit['tau_s']:g} s，完整训练段 τ={full_fit['tau_s']:g} s。")
    return {'baseline': baseline, 'observed': {'soak_1': y.tolist()},
            'candidates': [drift, dual],
            'split': (f'soak_1 第 2–{_CUTOFF} 分钟拟合，第 {_CUTOFF+1}–{len(train[2])+1} 分钟验证。'
                      '各模型从首分钟末递推，全程不以实测壳温重置。查询前用完整公开冷浸段重拟合。'
                      '查询覆盖第 2 分钟至首个出现 ≥6 W 负载的分钟之前。两条查询来自同一电芯。')}
