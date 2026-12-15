"""Validate a proposal and optionally run one training diagnostic. No model or network access."""
import argparse, csv, hashlib, json, math
from pathlib import Path
from collections import Counter
from statistics import fmean
import numpy as np

def require(ok, why):
    if not ok:
        raise ValueError(why)

def unique(pairs):
    require(len(dict(pairs))==len(pairs), 'Repeated field')
    return dict(pairs)

FEATURES=('rise','trend','load','ambient','offset','voltage','sag','age')
PENALTIES=(.05,.1,.2)

def normalized(term):
    require(type(term)==str and 0<len(term)<=40,'Unknown monomial')
    seg=term.split('*')
    require(len(seg)<=2 and all(t in FEATURES for t in seg),'Use only declared main effects or products')
    return '*'.join(sorted(seg))
def validate(a):
    require(set(a)=={'claim','alternative','base','add','probe','expect','falsifier'},'Unexpected proposal fields')
    for k in ('claim','alternative','falsifier'):
        require(isinstance(a[k],str) and 4<=len(a[k].strip())<=350 and a[k].isprintable(),'Invalid '+k)
    require(isinstance(a['base'],list) and 1<=len(a['base'])<=5,'Need 1 to 5 comparator terms')
    terms=[normalized(x) for x in a['base']+[a['add']]]
    require(len(set(terms))==len(terms),'Duplicate predictor or ineffective ablation')
    require(a['probe'] in ('leave_cell','late','penalty') and a['expect'] in ('time','cell','both'),'Invalid experiment')
    return dict(a,base=sorted(terms[:-1]),add=terms[-1])

def fit(train,query,terms,penalty=.1):
    """Ridge on standardized raw features. Equal weight to protocols, then cells, then cycles."""
    nc=Counter(r['cell'] for r in train)
    cp=Counter({c:len({r['cell'] for r in train if r['cohort']==c}) for c in {r['cohort'] for r in train}})
    w=np.array([1/(len(cp)*cp[r['cohort']]*nc[r['cell']]) for r in train])
    y=np.array([float(r['y']) for r in train])
    mu=w@y
    def features(rr):
        return np.array([[math.prod(float(r[k]) for k in normalized(t).split('*')) for t in terms] for r in rr])
    if not terms:return np.full(len(query),mu)
    x=features(train)
    center=w@x
    size=np.sqrt(w@((x-center)**2))
    size[size<1e-8]=1.
    z=(x-center)/size
    beta=np.linalg.solve((z.T*w)@z+penalty*np.eye(len(terms)),(z.T*w)@(y-mu))
    values=mu+((features(query)-center)/size)@beta
    require(np.all(np.isfinite(values)),'Bad forecast')
    return values.round(9)
def error(rr,pred):
    require(len(rr)==len(pred)>0,'Shape mismatch')
    per={}
    for r,v in zip(rr,pred):
        per.setdefault(r['cohort'],{}).setdefault(r['cell'],[]).append(float(r['y'])-float(v))
    by_cell={c:fmean(map(abs,z)) for g in per.values() for c,z in g.items()}
    group={k:fmean(by_cell[c] for c in g) for k,g in per.items()}
    under={k:max(0.,max(max(z) for z in g.values())) for k,g in per.items()}
    return dict(mae=fmean(group.values()),by_protocol=group,by_cell=by_cell,
                worst_cell=max(by_cell.values()),max_under=max(under.values()),under_by_protocol=under)
def design_probe(train,idea):
    kind=idea['probe']
    if kind=='late':
        # Last quarter of each training trajectory, independently by cell.
        limits={c:int(max(int(r['cycle']) for r in train if r['cell']==c)*.75) for c in {r['cell'] for r in train}}
        folds=[([r for r in train if int(r['cycle'])<=limits[r['cell']]],[r for r in train if int(r['cycle'])>limits[r['cell']]])]
    else:
        folds=[([r for r in train if r['cell']!=c],[r for r in train if r['cell']==c]) for c in sorted({r['cell'] for r in train})]
    out={}
    for penalty in (PENALTIES if kind=='penalty' else (.1,)):
        err=[]
        for z in (idea['base'],idea['base']+[idea['add']]):
            rr=[item for _,b in folds for item in b]
            pred=np.concatenate([fit(a,b,z,penalty) for a,b in folds])
            err.append(error(rr,pred))
        base,candidate=err
        out[str(penalty)]=dict(removed=round(base['mae'],5),proposed=round(candidate['mae'],5),
            gains={k:round(v-candidate['by_protocol'][k],5) for k,v in base['by_protocol'].items()},
            max_under=round(candidate['max_under'],4))
    return out

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('proposal',type=Path)
    parser.add_argument('--train',type=Path,help='Unmodified training file from the study organizer')
    opt=parser.parse_args()
    idea=validate(json.loads(opt.proposal.read_text(encoding='utf-8'),object_pairs_hook=unique))
    out={'proposal':idea}
    if opt.train:
        data=opt.train.read_bytes()
        require(hashlib.sha256(data).hexdigest()=='e29a374ccad9ac712c2fd2b3c49956d6a2852f36a61136e75aebd71d42c550f5','Expected the pinned train.csv')
        rows=list(csv.DictReader(data.decode('utf-8-sig').splitlines()))
        require(len(rows)==382 and all(r['mode']=='train' for r in rows),'Invalid training rows')
        out['experiment']=design_probe(rows,idea)
    print(json.dumps(out,ensure_ascii=False,indent=2,allow_nan=False))

if __name__=='__main__':
    main()
