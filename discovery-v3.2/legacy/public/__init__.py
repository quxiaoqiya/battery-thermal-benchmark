"""Common historical candidates and development-only diagnostics. Never opens private labels."""
from pathlib import Path
from functools import lru_cache
import json
from statistics import fmean
import numpy as np

from . import aging, pulse, thermal
from .criteria import compare

DATA=Path(__file__).resolve().parent/'task/environment/data'
CONTROL='last_increment'
# Name of the ablation and a falsifiable alternative for each fixed method.
TEXT={
    'dual_lag': ('单支热响应','单一热惯性已足够'),
    'plateau_drift': ('仅修正平台均值','平台误差恒定'),
    'residual_mean': ('单支热响应','平台残差会持续漂移'),
    'pressure_history': ('仅延续最近增量','短期变化更重要'),
    'pressure_pool': ('仅用同芯均速','电芯漂移方向不同'),
    'pressure_electrical': ('跨芯等周期均速','电性能退化与表压不同步'),
    'pressure_reversion': ('上次表压','表压可能持续单调漂移'),
    CONTROL: ('上次表压','末次增量含短期噪声'),
    'curvature': ('线性温度曲线','温差线性外推已足够'),
    'depletion': ('跨已放电量合并','局部匹配会放大噪声')
}
LABEL={
    'thermal':'最低壳温 °C。单支热响应。每段首次低于−20°C时已报警且漏报和误报均不增加，至少一段出现越界。',
    'aging':'表压变化百分点。保持上次读数。按电芯配对，不能据此推断产气或热失控。',
    'pulse':'连续供能档数。最近温档和已放电量。每个温档的高估次数不超过基线。'
}
MARGINS={'thermal':.05,'aging':.5,'pulse':.1}


@lru_cache(maxsize=1)
def _raw():
    return json.loads((DATA/'pulses.json').read_text(encoding='utf-8'))


def _temps():
    return {r['id']: str(r['ambient_C'])+'°C' for r in _raw()['train']+_raw()['query']}


@lru_cache(maxsize=1)
def _panels():
    tracks={d:m.prepare(DATA) for d,m in (('thermal',thermal),('aging',aging),('pulse',pulse))}
    heat=tracks['thermal']
    # Reuse the pre-existing constant-residual comparator of plateau_drift.
    drift=next(c for c in heat['candidates'] if c['name']=='plateau_drift')
    heat['candidates'].append(dict(name='residual_mean',claim='仅校正平台残差均值可降低最低壳温误差。',
        dev=drift['ablation_dev'],query=drift['ablation_query'],
        ablation_dev=heat['baseline']['dev'],ablation_query=heat['baseline']['query']))
    age=tracks['aging']
    hist=next(c for c in age['candidates'] if c['name']=='pressure_history')
    for name,k,claim in [('pressure_reversion',-.5,'回撤最近表压增量的一半可降低下期误差。'),
                         (CONTROL,1.,'延续最近表压增量可降低下期误差。')]:
        c=dict(name=name,claim=claim)
        for split in ('dev','query'):
            base=age['baseline'][split]
            recent=hist['ablation_'+split]
            c[split]={j:[x+k*(y-x) for x,y in zip(seq,recent[j])] for j,seq in base.items()}
            c['ablation_'+split]=base
        age['candidates'].append(c)
    return tracks


def _dev(d,t,c):
    return compare(d,t['observed'],t['baseline']['dev'],c['dev'],c['ablation_dev'],_temps())


def _span(seq):
    seq=list(seq)
    return [round(min(seq),4),round(max(seq),4)]


def _pressure():
    obs=aging._read((DATA.parents[1]/'instruction.md').read_text(encoding='utf-8'))
    dp={c:[s[i][2]-s[i-20][2] for i in [40,60,80]] for c,s in obs.items()}
    old=[x for seq in dp.values() for x in seq[:2]]
    now=[seq[2] for seq in dp.values()]
    return dict(dev_dp=_span(old),query_dp={c:round(s[2],4) for c,s in sorted(dp.items())},
                sign_switch=bool((min(old)>0>max(now)) or (max(old)<0<min(now))))


def _air():
    out={}
    for k in ('soak_1','soak_2','soak_3'):
        air,init,age,_=thermal._windows(DATA/(k+'.npz'),training=k=='soak_1')
        out[k]=[round(init,3),int(max(age)),*_span(air)]
    return out


def _domain(d,t):
    base=t['baseline']
    cards={}
    dev=None
    for c in t['candidates']:
        name=c['name']
        dev=_dev(d,t,c)
        ab,alt=TEXT[name]
        row=dict(claim=c['claim'],remove=ab,alternative=alt,
                 mae=round(dev['mae'],5),gain=round(dev['gain'],5),
                 ablation=round(dev['ablation'],5),same=dev['same_control'],
                 state=dev['state'],guard=dev['guard'],
                 group=[round(s['mae'],4) for s in dev['by_group'].values()])
        if d=='thermal':
            e=dev['by_group']['soak_1']
            row.update(alarm=[e['first_alarm'],e['delay_min'],e['recall'],e['missed'],e['false_alarms']],
                       query_alarm=[next((i for i,x in enumerate(y,2) if x< -20),None) for y in c['query'].values()])
        elif d=='aging':
            row['delta']=_span(c['query'][j][0]-base['query'][j][0] for j in c['query'])
        else:
            row['over']=[s['overclaims'] for s in dev['by_group'].values()]
            row['query_k']={g:_span(y[0] for key,y in c['query'].items() if _temps()[key]==g)
                            for g in sorted({_temps()[k] for k in c['query']})}
        cards[name]=row
    eligible=sorted(k for k in cards if k!=CONTROL)
    # Default compares all eligible candidates to the same baseline, never to unlike ablations.
    losses={c['name']:_dev(d,t,c)['mae'] for c in t['candidates'] if c['name']!=CONTROL}
    choice=min(losses,key=lambda k:(losses[k],k))
    if losses[choice]>=dev['baseline']-1.e-10:
        choice=None
    groups=dev['baseline_groups']
    result=dict(rule=LABEL[d],margin=MARGINS[d],baseline=round(dev['baseline'],5),
                group_keys=list(groups),base_group=[round(r['mae'],4) for r in groups.values()],
                cards=cards,eligible=eligible,controls=[CONTROL] if d=='aging' else [],default=choice)
    if d=='thermal':
        e=groups['soak_1']
        result.update(dev_onset=e['first_true'],base_alarm=[e['first_alarm'],e['delay_min'],e['recall'],e['missed'],e['false_alarms']],
                      context='alarm为开发首次报警分钟、首次命中延迟、召回、漏报、误报。query_alarm为两段预测首报。air为初壳温、最长平台分钟、最低及最高秒均温。null可表示未报警。',
                      air=_air())
    elif d=='aging':
        result.update(context='开发60、80周期，预测100周期。dp为上一间隔表压增量，delta为三芯查询预测相对持平修正范围。注意符号、量程和芯间差异。',**_pressure())
    else:
        result.update(context='开发按温档留一，查询0和−20°C。over为逐温档高估次数，query_k为预测档数范围。',
                      base_over=[r['overclaims'] for r in groups.values()],
                      query_Ah=_span(r['block_Ah'] for r in _raw()['query']))
    return result


def packet():
    return {d:_domain(d,t) for d,t in _panels().items()}


def _stress_age(t):
    rows=aging._read((DATA.parents[1]/'instruction.md').read_text(encoding='utf-8'))
    flipped={}
    for cell,series in rows.items():
        q,r,p=series[80]
        flipped[cell]=[series[i] for i in (20,40,60)]+[(q,r,2*series[60][2]-p)]
    forecast,_=aging._forecast(flipped)
    source={'pressure_history':'long','pressure_pool':'pooled','pressure_electrical':'electrical',
            'pressure_reversion':'recent',CONTROL:'recent'}
    results={}
    for c in t['candidates']:
        k=c['name']
        results[k]={cell:[round(c['query'][cell][0]-t['baseline']['query'][cell][0],4),
                          round((-.5 if k=='pressure_reversion' else 1.)*(values[source[k]]-values['hold']),4)]
                    for cell,values in forecast.items()}
    return dict(experiment='保持容量与电阻不变，反转60到80周期表压增量符号。各芯相对持平预测的修正量，依次为原输入和反转输入。只测敏感性，不含第100周期真值。',result=results)


def _stress_thermal(t):
    out={}
    for c in t['candidates']:
        trials={}
        for shift in (-.1,.1):
            z={k:[x+shift for x in seq] for k,seq in c['dev'].items()}
            r=compare('thermal',t['observed'],t['baseline']['dev'],z,c['ablation_dev'])
            e=r['by_group']['soak_1']
            trials[str(shift)]=[round(r['mae'],4),e['first_alarm'],e['delay_min'],e['missed'],e['false_alarms']]
        out[c['name']]=trials
    return dict(experiment='开发预测整体偏移正负0.1°C的敏感性。依次为MAE、首次报警、首次命中延迟、漏报、误报。偏移仅是压力测试假设。',result=out)


def _stress_pulse(t):
    q={r['id']:r['block_Ah'] for r in _raw()['train']}
    temps=_temps()
    results={}
    for group in sorted({temps[k] for k in t['observed']}):
        ids=sorted((k for k in t['observed'] if temps[k]==group),key=q.get)
        late=ids[len(ids)//2:]
        res={}
        for name,pred in [('baseline',t['baseline']['dev'])]+[(c['name'],c['dev']) for c in t['candidates']]:
            error=[pred[k][0]-t['observed'][k][0] for k in late]
            res[name]=[round(fmean(map(abs,error)),4),sum(e>0 for e in error),max(0,max(error))]
        results[group]=dict(n=len(late),min_Ah=q[late[0]],tail=res)
    return dict(experiment='各开发温档取已放电量靠后的半组，奇数时含中点。依次为MAE、高估次数和最大高估档数。',result=results)


def probe(domain,kind):
    """Re-evaluate declared development stress tests; never fit against query outcomes."""
    if domain not in MARGINS or kind not in ('stress','ablate'):
        raise ValueError('Invalid experiment')
    t=_panels()[domain]
    if kind=='stress':
        return {'aging':_stress_age,'thermal':_stress_thermal,'pulse':_stress_pulse}[domain](t)
    out={}
    for c in t['candidates']:
        r=_dev(domain,t,c)
        out[c['name']]=dict(remove=TEXT[c['name']][0],same=r['same_control'],
            delta={key:[round(r['baseline_groups'][key]['mae']-vals['mae'],4),
                        round(r['ablation_groups'][key]['mae']-vals['mae'],4)]
                   for key,vals in r['by_group'].items()})
    return dict(experiment='逐组去掉候选特色，delta为开发MAE相对公共基线和消融的改善，正值为优。same时只有一个参照。',result=out)
