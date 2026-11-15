#!/usr/bin/env python3
"""Reanalysis of the DTA evaluation. Run: python3 reanalysis.py <path to digital_twin_agent project>
Reimplements the decision path of src/agt/experiment_runner.asl + log_csv.java and
reuses generate_episodes.py unchanged (imported as a module)."""
import csv,json,math,random,statistics as st,sys,importlib.util
from pathlib import Path
P=Path(sys.argv[1]); HERE=Path(__file__).parent
spec=importlib.util.spec_from_file_location('gen',P/'tools/generate_episodes.py'); G=importlib.util.module_from_spec(spec); spec.loader.exec_module(G)
def dev(t,v):
    if t=='spo2':
        return 1.0 if v<85 else .75 if v<90 else .5 if v<94 else .25 if v<96 else 0.0
    if v<35 or v>150: return 1.0
    if v<40 or v>130: return .75
    if v<50 or v>110: return .5
    if v<60 or v>100: return .25
    return 0.0
def risk(t,v,c):
    pen=1-(.98 if c=='controlled' else .70)*.95
    return (.70 if t=='spo2' else .75)*dev(t,v)+(.30 if t=='spo2' else .25)*pen
dta=lambda t,v,c:risk(t,v,c)>.5
base=lambda t,v,c:(t=='hr' and v>100) or (t=='spo2' and v<94)
def cm(y,p):
    tp=sum(a and b for a,b in zip(y,p)); fp=sum((not a) and b for a,b in zip(y,p)); fn=sum(a and not b for a,b in zip(y,p)); tn=len(y)-tp-fp-fn
    pr=tp/(tp+fp) if tp+fp else 0; re=tp/(tp+fn) if tp+fn else 0; f=2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0
    return dict(n=len(y),tp=tp,fp=fp,fn=fn,tn=tn,precision=pr,recall=re,f1=f)
def load(f): return [dict(t=r['type'],v=float(r['value']),c=r['context'],y=r['gt']=='1',p=float(r['gt_prob']),s=float(r['severity'])) for r in csv.DictReader(open(f))]
def evalset(R):
    y=[r['y'] for r in R]; d=[dta(r['t'],r['v'],r['c']) for r in R]; b=[base(r['t'],r['v'],r['c']) for r in R]
    o=dict(dta=cm(y,d),baseline=cm(y,b))
    for c in ('controlled','noncontrolled'):
        i=[k for k,r in enumerate(R) if r['c']==c]
        o['dta_'+c]=cm([y[k] for k in i],[d[k] for k in i]); o['baseline_'+c]=cm([y[k] for k in i],[b[k] for k in i])
    return o,y,d,b
def boot(R,B=1000,seed=0):
    rng=random.Random(seed); n=len(R); o,y,d,b=evalset(R); C=[r['c']=='controlled' for r in R]
    Q={k:[] for k in 'recall f1 precision delta_signed delta_abs f1_dta_minus_base'.split()}
    for _ in range(B):
        ix=[rng.randrange(n) for _ in range(n)]
        Y=[y[i] for i in ix];D=[d[i] for i in ix];Ba=[b[i] for i in ix];Cc=[C[i] for i in ix]
        m=cm(Y,D);mb=cm(Y,Ba)
        f1c=cm([a for a,c in zip(Y,Cc) if c],[a for a,c in zip(D,Cc) if c])['f1'];f1n=cm([a for a,c in zip(Y,Cc) if not c],[a for a,c in zip(D,Cc) if not c])['f1']
        Q['recall'].append(m['recall']);Q['f1'].append(m['f1']);Q['precision'].append(m['precision']);Q['delta_signed'].append(f1c-f1n);Q['delta_abs'].append(abs(f1c-f1n));Q['f1_dta_minus_base'].append(m['f1']-mb['f1'])
    out={}
    for k,x in Q.items():
        s=sorted(x); out[k]=dict(mean=st.mean(x),std=st.stdev(x),lo=s[int(.025*B)],hi=s[int(.975*B)])
    return out
def gen(N,seed,beta=8.0,theta=.5):
    G.BETA=beta;G.THETA=theta;G.N_EPISODES=N;random.seed(seed)
    st8='controlled';t=0;nx=random.uniform(G.CONTEXT_SWITCH_MIN,G.CONTEXT_SWITCH_MAX);R=[]
    for i in range(N):
        if t>=nx:
            st8='noncontrolled' if st8=='controlled' else 'controlled';t=0;nx=random.uniform(G.CONTEXT_SWITCH_MIN,G.CONTEXT_SWITCH_MAX)
        e=G.generate_episode(i,random.random()<G.EMERGENCY_RATE,st8)
        R.append(dict(t=e['type'],v=e['value'],c=e['context'],y=e['gt']==1,p=e['gt_prob'],s=e['severity'])); t+=1
    return R
res={}
inp=load(P/'dta_input.csv')
res['regen_seed42_identical']=gen(5000,42)==inp
L=[r for r in csv.DictReader(open(P/'experiment_log.csv'))]
res['log_rows']=len(L);res['log_unique_episodes']=len({r['episode'] for r in L})
res['rule_matches_log']=sum(dta(r['type'],float(r['value']),r['context'])==(r['dta_alert']=='true') for r in L)
res['rule_static_equiv']=all(dta(t,v,c)==((t=='spo2' and v<90) or (t=='hr' and (v>130 or v<40))) for t in('spo2','hr') for c in('controlled','noncontrolled') for v in [x/10 for x in range(200,2300)])
one=inp[:1000]
res['N1000']=evalset(one)[0];res['N1000_boot']=boot(one)
res['N5000']=evalset(inp)[0];res['N5000_boot']=boot(inp)
def fpanal(R):
    fp=[r for r in R if dta(r['t'],r['v'],r['c']) and not r['y']]; tp=[r for r in R if dta(r['t'],r['v'],r['c']) and r['y']]; fn=[r for r in R if not dta(r['t'],r['v'],r['c']) and r['y']]
    return dict(n_fp=len(fp),fp_sev_ge_theta=sum(r['s']>=.5 for r in fp),fp_p_ge_05=sum(r['p']>=.5 for r in fp),mean_p_fp=st.mean(r['p'] for r in fp),mean_p_fn=st.mean(r['p'] for r in fn),fn_sev_ge_theta=sum(r['s']>=.5 for r in fn),n_fn=len(fn),mean_p_tp=st.mean(r['p'] for r in tp))
res['fp_N1000']=fpanal(one);res['fp_N5000']=fpanal(inp)
def oracle(R):
    # best achievable with full knowledge of P(y=1): threshold scan on gt_prob, and expected F1 at P>=.5
    y=[r['y'] for r in R];best=(0,0)
    for t in [i/100 for i in range(1,100)]:
        f=cm(y,[r['p']>=t for r in R])['f1']
        if f>best[0]: best=(f,t)
    return dict(best_f1=best[0],threshold=best[1],prevalence=sum(y)/len(y))
res['oracle_N1000']=oracle(one);res['oracle_N5000']=oracle(inp)
ms=[]
for s in range(30):
    o=evalset(gen(5000,s))[0]; ms.append(dict(seed=s,dta_f1=o['dta']['f1'],dta_rec=o['dta']['recall'],dta_prec=o['dta']['precision'],dta_fp=o['dta']['fp'],base_f1=o['baseline']['f1'],base_rec=o['baseline']['recall'],base_prec=o['baseline']['precision'],base_fp=o['baseline']['fp'],delta=o['dta_controlled']['f1']-o['dta_noncontrolled']['f1'],gt=sum(1 for _ in [0]) and 0))
res['multiseed']={k:dict(mean=st.mean(m[k] for m in ms),std=st.stdev(m[k] for m in ms),min=min(m[k] for m in ms),max=max(m[k] for m in ms)) for k in ms[0] if k not in('seed','gt')}
res['multiseed']['delta_positive_seeds']=sum(m['delta']>0 for m in ms);res['multiseed']['dta_f1_gt_base_seeds']=sum(m['dta_f1']>m['base_f1'] for m in ms)
g=[]
for be in (6,8,10):
    for th in (.45,.5,.55):
        o=evalset(gen(5000,42,be,th))[0]; g.append(dict(beta=be,theta=th,prev=(o['dta']['tp']+o['dta']['fn'])/5000,dta_p=o['dta']['precision'],dta_r=o['dta']['recall'],dta_f1=o['dta']['f1'],base_f1=o['baseline']['f1'],base_r=o['baseline']['recall'],dta_fp=o['dta']['fp'],base_fp=o['baseline']['fp']))
res['sensitivity']=g
ts=[int(r['timestamp']) for r in L]
res['latency_ms_per_episode_segments']=[(ts[e-1]-ts[s])/(e-s-1) for s,e in((0,1000),(1000,2000),(2000,3000))]
json.dump(res,open(HERE/'reanalysis_results.json','w'),indent=1)
print(json.dumps({k:v for k,v in res.items() if k not in('sensitivity',)},indent=0)[:7000])
for x in g: print({k:round(v,3) for k,v in x.items()})
