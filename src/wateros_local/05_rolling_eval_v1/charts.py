import os, shutil; HERE=os.path.dirname(os.path.abspath(__file__)); REF=os.path.join(HERE,"reference"); OUTD=os.path.join(HERE,"outputs"); os.makedirs(OUTD,exist_ok=True); os.chdir(OUTD)  # reruns write ONLY to outputs/; reference/ keeps the delivered originals
import json,pandas as pd,numpy as np,matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
r=json.load(open('rolling_report.json')); M=['persistence','trailing7','stage_mean','lgbm_direct','lgbm_residual','ridge_residual']
col=dict(zip(M,['#222','#888','#c9a','#d62728','#ff9f1c','#1f77b4']))
N={'wheat':[('Initial',30),('Development',65),('Mid-Season',40),('Late-Season',30)],'rice':[('Initial',30),('Development',30),('Mid-Season',60),('Late-Season',30)]}
fig,ax=plt.subplots(2,2,figsize=(15,9))
for i,c in enumerate(['wheat','rice']):
    o=pd.read_csv(f'rolling_{c}_predictions.csv'); ev=o.dropna(subset=['lgbm_direct'])
    a=ax[0,i]; a.plot(o.tage,o.y,'k-',lw=2,label='actual ETc'); 
    for k in ['persistence','lgbm_direct','lgbm_residual','ridge_residual']: a.plot(ev.tage,ev[k],lw=1,color=col[k],label=k)
    b=np.cumsum([n for _,n in N[c]]); [a.axvline(x,ls=':',c='gray') for x in b[:-1]]
    a.set_title(f'{c}: rolling next-day forecast vs actual (stage boundaries dotted)'); a.set_xlabel('target crop day'); a.set_ylabel('ETc mm/day'); a.legend(fontsize=7)
    a=ax[1,i]; names=[n for n,_ in N[c]]; w=0.13
    for j,k in enumerate(M):
        v=[r['crops'][c]['stages'][s].get('MAE',{}).get(k,np.nan) if 'MAE' in r['crops'][c]['stages'][s] else np.nan for s in names]
        a.bar(np.arange(4)+j*w,v,w,color=col[k],label=k)
    base=[r['crops'][c]['stages'][s]['baseline_only_MAE']['persistence'] for s in names]
    a.plot(np.arange(4)+2.5*w,base,'k_',ms=22,label='persistence, all days incl. unevaluated');
    a.set_xticks(np.arange(4)+2.5*w); a.set_xticklabels([f"{s}\nML eval days: {r['crops'][c]['stages'][s]['target_days_evaluated_all_methods']}/{r['crops'][c]['stages'][s]['target_days_in_data']}" for s in names],fontsize=8)
    a.set_ylabel('MAE mm/day (lower better)'); a.set_title(f'{c}: MAE by growth stage'); a.legend(fontsize=6)
plt.tight_layout(); plt.savefig('rolling_overview.png',dpi=110)
fig,ax=plt.subplots(1,2,figsize=(14,4))
for i,c in enumerate(['wheat','rice']):
    ev=pd.read_csv(f'rolling_{c}_predictions.csv').dropna(subset=['lgbm_direct'])
    for k in ['persistence','trailing7','lgbm_direct','lgbm_residual','ridge_residual']: ax[i].plot(ev.tage,np.cumsum((ev[k]-ev.y).abs()),color=col[k],label=k)
    ax[i].set_title(f'{c}: cumulative absolute error (evaluated days)'); ax[i].set_xlabel('target crop day'); ax[i].legend(fontsize=7)
plt.tight_layout(); plt.savefig('rolling_cumulative_error.png',dpi=110)
