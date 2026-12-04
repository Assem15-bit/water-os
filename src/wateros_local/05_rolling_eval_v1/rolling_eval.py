import os, shutil; HERE=os.path.dirname(os.path.abspath(__file__)); REF=os.path.join(HERE,"reference"); OUTD=os.path.join(HERE,"outputs"); os.makedirs(OUTD,exist_ok=True); os.chdir(OUTD)  # reruns write ONLY to outputs/; reference/ keeps the delivered originals
for _c in ("wheat","rice"):
    _d=os.path.join(OUTD,f"daily_{_c}.csv")
    if not os.path.exists(_d): shutil.copy2(os.path.join(REF,f"daily_{_c}.csv"),_d)
#!/usr/bin/env python3
"""WATER OS rolling-origin (expanding-window) next-day reference-ETc evaluation.
Input: daily_<crop>.csv (field-mean per origin day; field spread <=0.025 mm/day, checked).
Protocol is fixed BEFORE running; no hyperparameter tuning, nothing chosen on results.
- Origin day t (end of day t) -> forecast ETc of day t+1. Models see only pairs whose TARGET date <= t (fully realised).
- Expanding window, min train = MIN_TRAIN pairs, refit every REFIT days (model frozen between refits).
- Methods: persistence, trailing-7 mean, expanding stage-mean (past targets only), LGBM direct, LGBM residual-on-persistence (exploratory),
  Ridge residual-on-persistence (exploratory). LGBM/Ridge hyperparameters fixed a priori.
"""
import json, numpy as np, pandas as pd, lightgbm as lgb
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler
SEED=20261124; MIN_TRAIN=45; REFIT=7; BLOCK=7; NBOOT=1000
STAGES={'wheat':[('Initial',30),('Development',65),('Mid-Season',40),('Late-Season',30)],
        'rice':[('Initial',30),('Development',30),('Mid-Season',60),('Late-Season',30)]}
W=['origin_temperature_c','origin_tmax_c','origin_tmin_c','origin_humidity_pct','origin_rainfall_mm','origin_wind_speed_m_s','origin_solar_radiation_mj_m2_day']
def stage_of(age,crop):
    b=np.cumsum([n for _,n in STAGES[crop]]); return np.searchsorted(b[:-1],age,side='right')
def run(crop):
    d=pd.read_csv(f'daily_{crop}.csv').sort_values('origin_date').reset_index(drop=True)
    d['age']=d.origin_days_since_planting.round().astype(int); d['tage']=d.age+1
    d['stage']=stage_of(d.tage.values,crop); d['y']=d.target_reference_etc_mm_day; d['etc0']=d.origin_reference_etc_mm_day
    d['etc_lag1']=d.etc0.shift(1).fillna(d.etc0); d['d_etc']=d.etc0-d.etc_lag1
    d['t7']=d.etc0.rolling(7,min_periods=1).mean()
    F=W+['age','etc0','d_etc','t7']; n=len(d)
    P={k:np.full(n,np.nan) for k in ['persistence','trailing7','stage_mean','lgbm_direct','lgbm_residual','ridge_residual']}
    P['persistence']=d.etc0.values.copy(); P['trailing7']=d.t7.values.copy()
    refit_log=[]; models=None
    for t in range(n):
        # stage mean from realised targets: pairs i<t whose target day (i+1) <= t  => i<=t-1
        tr=np.arange(0,t)  # pairs 0..t-1 have targets realised by end of day t
        if len(tr)>0:
            m=d.stage.values[tr]==d.stage.values[t]
            P['stage_mean'][t]=d.y.values[tr][m].mean() if m.any() else d.y.values[tr].mean()  # fallback: past all-stage mean when stage unseen
        if len(tr)<MIN_TRAIN: continue
        if models is None or (t-MIN_TRAIN)%REFIT==0:
            X=d[F].values[tr]; y=d.y.values[tr]; r=y-d.etc0.values[tr]
            p=dict(objective='regression_l2',learning_rate=0.05,num_leaves=7,min_data_in_leaf=5,feature_fraction=0.9,verbosity=-1,num_threads=1,seed=SEED,deterministic=True,force_row_wise=True)
            m1=lgb.train(p,lgb.Dataset(X,y),200); m2=lgb.train(p,lgb.Dataset(X,r),200)
            sc=StandardScaler().fit(X); m3=Ridge(alpha=10.0).fit(sc.transform(X),r)
            models=(m1,m2,sc,m3); refit_log.append({'origin_index':t,'origin_date':d.origin_date[t],'train_pairs':int(len(tr))})
        m1,m2,sc,m3=models; x=d[F].values[t:t+1]
        P['lgbm_direct'][t]=m1.predict(x)[0]; P['lgbm_residual'][t]=d.etc0[t]+m2.predict(x)[0]; P['ridge_residual'][t]=d.etc0[t]+m3.predict(sc.transform(x))[0]
    out=d[['origin_date','target_date','tage','stage','y','etc0','tgt_min','tgt_max']].copy()
    for k,v in P.items(): out[k]=v
    return d,out,refit_log
def block_boot(diff,block=BLOCK,seed=SEED):
    n=len(diff)
    if n<block: return None
    rng=np.random.default_rng(seed); starts=np.arange(n-block+1); nb=int(np.ceil(n/block)); s=[]
    for _ in range(NBOOT):
        idx=np.concatenate([np.arange(x,x+block) for x in rng.choice(starts,nb)])[:n]; s.append(diff[idx].mean())
    return [float(np.percentile(s,2.5)),float(np.percentile(s,97.5))]
if __name__=='__main__':
    METH=['persistence','trailing7','stage_mean','lgbm_direct','lgbm_residual','ridge_residual']
    rep={'protocol':dict(MIN_TRAIN=MIN_TRAIN,REFIT=REFIT,BLOCK=BLOCK,NBOOT=NBOOT,seed=SEED),'crops':{}}
    for crop in ['wheat','rice']:
        d,o,log=run(crop); o.to_csv(f'rolling_{crop}_predictions.csv',index=False)
        ev=o.dropna(subset=['lgbm_direct']).copy()  # common evaluated set for all methods
        sn=[n for n,_ in STAGES[crop]]; c={'n_pairs_total':len(o),'n_evaluated_common':len(ev),'refits':len(log),'first_eval_target_date':ev.target_date.iloc[0],'last_eval_target_date':ev.target_date.iloc[-1],'stages':{}}
        for si,sname in enumerate(sn):
            allst=o[o.stage==si]; es=ev[ev.stage==si]
            e={'target_days_in_data':int(len(allst)),'target_days_evaluated_all_methods':int(len(es))}
            e['baseline_only_MAE']={k:float((allst[k]-allst.y).abs().mean()) for k in ['persistence','trailing7'] if len(allst)}
            if len(es):
                e['MAE']={k:float((es[k]-es.y).abs().mean()) for k in METH if es[k].notna().all()}
                e['RMSE']={k:float(np.sqrt(((es[k]-es.y)**2).mean())) for k in METH if es[k].notna().all()}
                e['mean_y']=float(es.y.mean()); e['mean_abs_daily_change_y']=float(es.y.diff().abs().mean()) if len(es)>1 else None
                e['diff_vs_persistence_MAE_ci95_block7']={k:block_boot(((es[k]-es.y).abs()-(es.persistence-es.y).abs()).values) for k in ['lgbm_direct','lgbm_residual','ridge_residual']}
            c['stages'][sname]=e
        c['overall']={'MAE':{k:float((ev[k]-ev.y).abs().mean()) for k in METH},'RMSE':{k:float(np.sqrt(((ev[k]-ev.y)**2).mean())) for k in METH}}
        c['overall']['diff_vs_persistence_MAE_ci95_block7']={k:block_boot(((ev[k]-ev.y).abs()-(ev.persistence-ev.y).abs()).values) for k in ['lgbm_direct','lgbm_residual','ridge_residual']}
        c['overall']['days_model_better_than_persistence']={k:int(((ev[k]-ev.y).abs()<(ev.persistence-ev.y).abs()).sum()) for k in ['lgbm_direct','lgbm_residual','ridge_residual']}
        # novelty: first 7 target days of each stage vs rest (evaluated)
        ev['since_stage']=ev.groupby('stage').cumcount()
        # include count of days since stage start using tage
        starts=np.cumsum([0]+[n for _,n in STAGES[crop]])[:-1]; ev['dss']=ev.tage-1-starts[ev.stage.values]
        nov=ev[ev.dss<7]; rest=ev[ev.dss>=7]
        c['stage_entry_first7_vs_rest_MAE']={'first7_n':int(len(nov)),'rest_n':int(len(rest)),
          'first7':{k:float((nov[k]-nov.y).abs().mean()) for k in METH} if len(nov) else None,'rest':{k:float((rest[k]-rest.y).abs().mean()) for k in METH}}
        c['max_field_spread_in_target_mm']=float((o.tgt_max-o.tgt_min).max()); rep['crops'][crop]=c
        pd.DataFrame(log).to_csv(f'rolling_{crop}_refit_log.csv',index=False)
    json.dump(rep,open('rolling_report.json','w'),indent=1,ensure_ascii=False); print(json.dumps(rep,indent=1,ensure_ascii=False))
