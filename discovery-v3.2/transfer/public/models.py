"""Public V3.1 temperature-gap replay. No query targets in this directory."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path
from statistics import mean

import numpy as np

HERE = Path(__file__).resolve().parent
KNOWN = ('VP010', 'VP011')
UNSEEN = 'VP012'
FEATURES = {
    'base': (), 'surf': ('S',), 'volt': ('V',), 'age': ('N',),
    'sv': ('S','V'), 'sn': ('S','N'), 'vn': ('V','N'),
    'full': ('S','V','N'), 'cross': ('S','V','N','S*N'),
}
# Each entry removes exactly one term. The interaction is dropped first.
ABLATE = {
    'base': [], 'surf': ['base'], 'volt': ['base'], 'age': ['base'],
    'sv': ['surf','volt'], 'sn': ['surf','age'], 'vn': ['volt','age'],
    'full': ['sv','sn','vn'], 'cross': ['full'],
}
PENALTY = 0.1
GRID = (0.05, PENALTY, 0.2)


def load(folder=HERE):
    tables = []
    for part in ('train','dev','query'):
        with (folder/(part+'.csv')).open(encoding='utf-8',newline='') as f:
            reader = csv.DictReader(f)
            want = ['cell','cycle','rise_C','voltage_V'] + ([] if part=='query' else ['gap_C'])
            if reader.fieldnames != want:
                raise ValueError('Unexpected '+part+' columns')
            rows = list(reader)
        if any(set(r)!=set(want) or not all(np.isfinite(float(r[k])) for k in want[1:]) for r in rows):
            raise ValueError('Invalid public observation')
        tables.append(rows)
    return tables


def targets(rows):
    return np.array([float(r['gap_C']) for r in rows])


def make_predictor(train, penalty=PENALTY):
    """Compute all scaling from fitted cells. Each represented cell has equal mass."""
    counts = Counter(r['cell'] for r in train)
    if not counts or set(counts)-set(KNOWN) or penalty not in GRID:
        raise ValueError('Use the registered training cells and penalty grid')
    if any(int(r['cycle']) not in range(1,41 if r['cell']=='VP011' else 61) for r in train):
        raise ValueError('Training cannot include development or query cycles')
    weights = np.array([1/(len(counts)*counts[r['cell']]) for r in train])
    y = targets(train)
    mu = weights @ y

    def matrix(rows):
        return np.array([[float(r[k]) for k in ('rise_C','voltage_V','cycle')] for r in rows])

    raw = matrix(train)
    center = weights @ raw
    scale = np.sqrt(weights @ ((raw - center)**2))
    if not np.all(np.isfinite(scale) & (scale>1e-12)):
        raise ValueError('Degenerate training feature')

    def design(rows):
        s,v,n = ((matrix(rows)-center)/scale).T
        return np.column_stack((s,v,n,s*n))

    terms = ('S','V','N','S*N')
    full = design(train)
    offset = weights @ full
    unit = np.sqrt(weights @ ((full-offset)**2))
    if not np.all(np.isfinite(unit) & (unit>1e-12)):
        raise ValueError('Degenerate training feature')
    z = (full-offset)/unit
    params = {}
    for model, keys in FEATURES.items():
        if not keys:
            continue
        matrix_id = [terms.index(t) for t in keys]
        a = z[:,matrix_id]
        beta = np.linalg.solve((a.T*weights)@a + penalty*np.eye(len(keys)),(a.T*weights)@(y-mu))
        params[model] = matrix_id, beta

    def predict(rows):
        out = {'base':np.full(len(rows),mu)}
        data = (design(rows)-offset)/unit
        for model, (index,beta) in params.items():
            out[model] = mu + data[:,index] @ beta
        return {k:np.round(v,10) for k,v in out.items()}
    return predict


def group_errors(rows, forecast, groups):
    if len(rows)!=len(forecast) or not np.isfinite(forecast).all():
        raise ValueError('Missing or invalid predictions')
    errors = np.abs(targets(rows) - forecast)
    cells = np.array([r['cell'] for r in rows])
    if set(cells)!=set(groups):
        raise ValueError('Unexpected evaluation cells')
    return {c:float(np.mean(errors[cells==c])) for c in groups}


def development(train, dev, penalty=PENALTY, leave_one_out=False):
    if not leave_one_out:
        preds = make_predictor(train,penalty)(dev)
        return {m:group_errors(dev,v,KNOWN) for m,v in preds.items()}
    # One real cell per fit, no copied rows. Evaluate the other cell at cycles 61–80.
    result = {m:{} for m in FEATURES}
    for held in KNOWN:
        fitted = [r for r in train if r['cell']!=held]
        val = [r for r in dev if r['cell']==held]
        preds = make_predictor(fitted,penalty)(val)
        for m,v in preds.items():
            result[m][held] = group_errors(val,v,[held])[held]
    return result


def menu(train,dev):
    by_cell = development(train,dev)
    loss = {m:round(mean(g.values()),7) for m,g in by_cell.items()}
    default = min(loss,key=lambda m:(loss[m],m))
    cards = {}
    for m,keys in FEATURES.items():
        cards[m] = dict(
            features=list(keys),groups={k:round(v,7) for k,v in by_cell[m].items()},
            dev_mae=loss[m],ablations=ABLATE[m][:],
            gain_vs_base=round(loss['base']-loss[m],7),
            gain_vs_default=round(loss[default]-loss[m],7))
    return dict(
        target='5 A 放电 4 Ah 前后 30 秒内芯壳温差中位数，窗口结束时同步估计，单位 °C。V3 旧队列回放。',
        features=dict(S='表面温升°C',V='端电压V',N='循环序号，非实测健康度',**{'S*N':'标准化温升乘标准化循环序号'}),
        fit='电芯等权岭回归，base 为等权训练均值。仅在训练段拟合。',
        penalty=PENALTY,grid=list(GRID),
        split='VP010/011 训练1–60/1–40，开发均61–80。时间外推均81–100。新芯VP012为1–100。',
        metric='两个终点分别最小化MAE，时间外推按两芯等权，新芯独立列出。改善为对照减候选。',
        default=default,models=cards)


def menu_text(train,dev):
    return json.dumps(menu(train,dev),ensure_ascii=False,indent=2,allow_nan=False)+'\n'


def packet():
    train,dev,query = load()
    result = menu(train,dev)
    cards = result.pop('models')
    def span(rows):
        vals = [float(r['rise_C']) for r in rows]
        return [min(vals),max(vals)]
    lo,hi = span(train)
    scope = {}
    for cell in (*KNOWN,UNSEEN):
        rows = [r for r in query if r['cell']==cell]
        scope[cell] = dict(n=len(rows),rise_C=span(rows),
                           outside_S=sum(not lo<=float(r['rise_C'])<=hi for r in rows))
    return dict(**result,cards=cards,eligible=list(cards),controls=[],
                train_rise_C=[lo,hi],query=scope,
                warning='outside_S 为表面温升超出训练范围的窗口数。目标与 S 共用表温，注意测量耦合。新芯只有一枚。')


def probe(kind):
    if kind not in ('stress','ablate'):
        raise ValueError('Unknown transfer probe')
    train,dev,_ = load()
    if kind=='stress':
        by_lambda = {}
        for penalty in GRID:
            standard = development(train,dev,penalty)
            held = development(train,dev,penalty,True)
            by_lambda[str(penalty)] = {
                m:[round(v,4) for v in (mean(standard[m].values()), *held[m].values(), mean(held[m].values()))]
                for m in FEATURES}
        return dict(method='每个惩罚系数各拟合双芯和两个单芯模型，均仅在61–80评估。单芯时只用另一芯训练。',
                    columns=['双芯开发MAE','留VP010','留VP011','留芯等权MAE'],
                    values=by_lambda,unit='°C',fixed_penalty=PENALTY)
    pred = make_predictor(train)(dev)
    segments = {}
    for start in (61,71):
        idx = [i for i,r in enumerate(dev) if start<=int(r['cycle'])<start+10]
        segment = [dev[i] for i in idx]
        segments[f'{start}–{start+9}'] = {
            m:[round(v,4) for v in group_errors(segment,p[idx],KNOWN).values()] for m,p in pred.items()}
    loss = development(train,dev)
    diff = {m:{a:[round(loss[a][k]-loss[m][k],4) for k in KNOWN] for a in refs}
            for m,refs in ABLATE.items() if refs}
    return dict(method='开发前后各10周期分芯MAE。消融改善为去掉一项后的MAE减当前模型MAE，正值代表加入该项有益。',
                cells=list(KNOWN),unit='°C',window_mae=segments,gain_vs_ablations=diff)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('task',nargs='?',default='menu',choices=['menu','packet','stress','ablate'])
    mode = ap.parse_args().task
    if mode=='menu':
        print(menu_text(*load()[:2]),end='')
    else:
        print(json.dumps(packet() if mode=='packet' else probe(mode),ensure_ascii=False,indent=2,allow_nan=False))
