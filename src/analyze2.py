import pandas as pd, numpy as np, glob
R=pd.concat([pd.read_csv(f) for f in glob.glob('v2_rice_*_all.csv')]); R.to_csv('all_results_rice.csv',index=False)
Wr=pd.concat([pd.read_csv(f) for f in glob.glob('v2_wheat_*_robust.csv')])
W=pd.read_csv('all_results.csv'); W['case']='wheat'; W=pd.concat([W,Wr]); W.to_csv('all_results_wheat_plus_robust.csv',index=False)
key=['seed','pattern','scenario','C_days']
def cvar(x,p=0.1):
    x=np.sort(np.asarray(x)); k=max(1,int(len(x)*p)); return x[:k].mean()
for name,df in [('RICE',R),('WHEAT',W)]:
    print('=====',name,len(df)//df.method.nunique(),'conditions')
    print(df.groupby('method')[['yield_idx','service','min_zone','jain','waste_frac']].mean().round(3))
    base=df[df.method.isin(['by_area','by_demand'])].groupby(key).yield_idx.max().rename('bb').reset_index()
    for m in ['daily_LP_svr','MPC_svr','MPC_svr_robust','MPC_svr_fair','MPC_oracle']:
        x=df[df.method==m]
        if x.empty: continue
        x=x.merge(base,on=key); d=(x.yield_idx-x.bb)*100
        print(m,'vs best baseline: mean %+.2f | win %d tie %d loss %d / %d | by C %s'%(d.mean(),(d>0.2).sum(),(d.abs()<=0.2).sum(),(d<-0.2).sum(),len(d),x.assign(d=d).groupby('C_days').d.mean().round(2).to_dict()))
    sv=df.groupby('method').service.mean()
    print('tail (worst & CVaR10 of yield_idx / of min_zone):')
    for m in ['by_demand','by_area','MPC_svr','MPC_svr_robust','MPC_svr_fair']:
        x=df[df.method==m]
        if x.empty: continue
        print(' ',m,'worst %.3f cvar10 %.3f | worst zone: worst %.3f cvar10 %.3f | service cvar10 %.3f'%(x.yield_idx.min(),cvar(x.yield_idx),x.min_zone.min(),cvar(x.min_zone),cvar(x.service)))
    a=df[df.method=='MPC_svr_robust'].set_index(key); b=df[df.method=='MPC_svr'].set_index(key)
    if len(a):
        dd=((a.yield_idx-b.yield_idx)*100); print('robust - MPC_svr: mean %.3f pts, min %.3f max %.3f; min_zone diff mean %.3f'%(dd.mean(),dd.min(),dd.max(),((a.min_zone-b.min_zone)*100).mean()))
    t=df[df.method=='MPC_svr'].pivot_table(index=key[:3],columns='C_days',values='yield_idx')
    print('tank value MPC_svr: C3-C0 %.2f C14-C0 %.2f'%(((t[3]-t[0])*100).mean(),((t[14]-t[0])*100).mean()))
