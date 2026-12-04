import pandas as pd, numpy as np, glob, itertools
df=pd.concat([pd.read_csv(f) for f in glob.glob('main_1*.csv')])
df.to_csv('all_results.csv',index=False)
key=['seed','pattern','scenario','C_days']
p=df.pivot_table(index=key,columns='method',values='yield_idx').reset_index()
def signflip(x):
    x=np.asarray(x); obs=x.mean(); n=len(x)
    allm=[(x*np.array(s)).mean() for s in itertools.product([1,-1],repeat=n)] if n<=14 else None
    return float(np.mean(np.abs(allm)>=abs(obs)-1e-12))
print('MEAN yield index by method (all conditions):'); print(df.groupby('method')[['yield_idx','min_zone','jain','waste_frac']].mean().round(4))
for m in ['daily_LP_svr','MPC_clim','MPC_svr','MPC_oracle']:
    d=(p[m]-p['by_demand'])*100
    print(m,'vs by_demand: mean %+.2f pts | wins %d ties(<0.2) %d losses %d of %d'%(d.mean(),(d>0.2).sum(),(d.abs()<=0.2).sum(),(d<-0.2).sum(),len(d)))
print('\nBy C_days (MPC_svr - by_demand, pts):'); p['d']=(p.MPC_svr-p.by_demand)*100
print(p.groupby('C_days').d.mean().round(2))
print(p.groupby('pattern').d.mean().round(2)); print(p.groupby('scenario').d.mean().round(2))
# per-design paired means for sign-flip
dd=p.groupby('seed').d.mean(); print('per-design mean MPC_svr-by_demand:',dd.round(2).to_dict(),'signflip p=',signflip(dd))
for a,b in [('MPC_svr','MPC_clim'),('MPC_svr','daily_LP_svr'),('MPC_oracle','MPC_svr')]:
    x=((p[a]-p[b])*100).groupby(p.seed).mean(); print(a,'-',b,'per-design',x.round(2).to_dict(),'mean %.2f'%x.mean())
print('\nMin-zone yield mean:'); print(df.groupby('method').min_zone.mean().round(3))
print(df[df.C_days==14].groupby('method')[['yield_idx','waste_frac']].mean().round(3))
print(df.groupby(['C_days','method']).yield_idx.mean().unstack().round(3))
