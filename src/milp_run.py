"""MILP rotation-schedule test. python milp_run.py <seed> <tank_days>"""
import sys,time,csv,os; sys.path.insert(0,'/downloads/opt2')
from wo2 import *
seed=int(sys.argv[1]); C=int(sys.argv[2])
d=make_design(seed); T=d['T']; Z=len(d['zones']); f=0.8*d['Dtot']/T
def sched(kind,rs=0):
    G=np.zeros((Z,T)); rng=np.random.default_rng(rs)
    for z in range(Z):
        for cy in range(-(-T//10)):
            s={'same':0,'rr':z%8,'rand':int(rng.integers(8))}[kind]
            G[z,cy*10+s:min(cy*10+s+3,T)]=1
    return G
fc=forecast(d,'clim',0,T); infl=np.full(T,f)
t0=time.time()
G,info=plan(d,0,T,np.zeros(Z),0.5*C*f,fc,infl,C*f,3*f,alpha=0.0,vterm=0,mip=dict(tl=40,gap=0.005))
ts=time.time()-t0
S={'same_start(given)':sched('same'),'round_robin':sched('rr'),'random_a':sched('rand',1),'random_b':sched('rand',2),'MILP':G,'always_open':np.ones((Z,T))}
new=not os.path.exists('milp_results.csv')
with open('milp_results.csv','a',newline='') as fh:
    w=csv.writer(fh)
    if new: w.writerow(['seed','tank','scenario','schedule','yield','min_zone','waste_frac','service','milp_gap','milp_s','open_frac'])
    for sc,(cut,cs,cl) in {'no_cut':(0,0,0),'cut40x20':(0.4,70,20)}.items():
        for k,g in S.items():
            r=simulate(d,'mpc','svr',10,C,0.8,'flat',cut,cs,cl,known=False,gate=g)
            w.writerow([seed,C,sc,k,r['yield_idx'],r['min_zone'],r['waste_frac'],r['service'],info['gap'] if k=='MILP' else '',round(ts,1) if k=='MILP' else '',g.mean()])
print(seed,C,'done',round(time.time()-t0),info)
