"""V3.1 frozen, unit-aware comparisons. No file or outcome access."""
from collections import defaultdict
from math import isfinite
from statistics import fmean

MARGIN = {'thermal': .05, 'aging': .5, 'pulse': .1}
EPS = 1e-10


def _valid(domain, panel, truth):
    if not panel or panel.keys() != truth.keys():
        raise ValueError('Mismatched records')
    for key, values in panel.items():
        if not isinstance(values, list) or not values or len(values) != len(truth[key]):
            raise ValueError('Mismatched samples')
        for x in values:
            if type(x) not in (int, float) or not isfinite(x):
                raise ValueError('Finite scalar required')
            if domain == 'pulse' and not (type(x) is int and 0 <= x <= 5):
                raise ValueError('Expected an integer current level')


def event_minutes(y, z, first):
    actual = {i for i,v in enumerate(y,first) if v < -20.}
    alarm = {i for i,v in enumerate(z,first) if v < -20.}
    overlap = actual & alarm
    onset = min(actual,default=None)
    hit = min(overlap,default=None)
    return dict(first_true=onset, first_alarm=min(alarm,default=None),
                first_hit=hit, delay_min=hit-onset if hit is not None else None,
                timely=onset in alarm if actual else None,
                recall=len(overlap)/len(actual) if actual else None,
                positives=len(actual), detected=len(overlap),
                missed=len(actual-alarm), false_alarms=len(alarm-actual))


def _groups(d, truth, pred, temps):
    _valid(d,pred,truth)
    errors = defaultdict(list)
    extra = {}
    for key, y in truth.items():
        z = pred[key]
        group = temps[key] if d == 'pulse' else key
        e = [p-a for a,p in zip(y,z)]
        errors[group].extend(e)
        if d == 'thermal':
            extra[group] = event_minutes(y,z,61 if key=='soak_1' else 2)
    out = {}
    for g,e in sorted(errors.items()):
        row = dict(mae=fmean(map(abs,e)), n=len(e), **extra.get(g,{}))
        if d == 'pulse':
            row.update(overclaims=sum(x>0 for x in e), max_overclaim=max(0,max(e)))
        out[g]=row
    return out


def compare(d, truth, base, pred, ablated, temps=None):
    """Score one split. Repeated comparators count once, control failure never promotes a claim."""
    margin=MARGIN[d]
    _valid(d,truth,truth)
    same=base==ablated
    b,c,a=(_groups(d,truth,v,temps) for v in (base,pred,ablated))
    refs={'baseline':b}
    if not same:
        refs['ablation']=a
    def avg(rows):
        return fmean(row['mae'] for row in rows.values())
    value=avg(c)
    gains={k:avg(r)-value for k,r in refs.items()}
    wins=sum(all(c[g]['mae']+EPS < r[g]['mae'] for r in refs.values()) for g in c)
    support=wins*2>len(c) and min(gains.values())>=margin-EPS
    opposite=any(gains[k]<=-margin+EPS and
                 2*sum(c[g]['mae']>r[g]['mae']+EPS for g in c)>len(c)
                 for k,r in refs.items())
    checks={}
    for g,x in c.items():
        if d=='thermal':
            # An early spurious spike that clears before onset cannot satisfy timeliness.
            checks[g]=(x['false_alarms']<=b[g]['false_alarms'] and x['missed']<=b[g]['missed']
                       and (x['timely'] if x['positives'] else not x['false_alarms']))
        elif d=='pulse':
            checks[g]=x['overclaims']<=b[g]['overclaims']
        else:
            checks[g]=True  # No validated alarm threshold exists for relative pressure.
    assessable=d!='thermal' or any(x['positives'] for x in c.values())
    guard=all(checks.values()) and assessable
    result=dict(state='opposite' if opposite else ('passes' if support and guard else 'uncertain'),
                predictive_state='opposite' if opposite else ('passes' if support else 'uncertain'),
                mae=value,baseline=avg(b),ablation=avg(a),gain=avg(b)-value,
                relative_gain=1-value/avg(b) if avg(b)>0 else None,
                same_control=same, distinct_references=len(refs),margin=margin,
                wins=wins,groups=len(c),guard=guard,guard_assessable=assessable,
                guard_by_group=checks,by_group=c,baseline_groups=b,ablation_groups=a)
    if d=='thermal':
        n=sum(r['positives'] for r in c.values())
        result.update(recall=sum(r['detected'] for r in c.values())/n if n else None,
                      missed=sum(r['missed'] for r in c.values()),
                      false_alarms=sum(r['false_alarms'] for r in c.values()))
    if d=='pulse':
        result.update(overclaims=sum(r['overclaims'] for r in c.values()),
                      worst_by_mae=max(c,key=lambda g:c[g]['mae']))
    return result
