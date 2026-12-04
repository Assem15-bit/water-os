import wo2, pandas as pd, itertools
rows=[]
import sys
for q in [float(x) for x in sys.argv[1:]]:
  for seed in range(6):
    d=wo2.make_design(seed)
    for pat in ['cont','rot10']:
      for cut,cl in [(0,0),(0.4,20)]:
        for name,pol,info,H in [('demand','demand',None,0),('area','area',None,0),('oracle30','mpc','oracle',30)]:
          r=wo2.simulate(d,pol,info,H,3,q,pat,cut,70,cl,known=True)
          rows.append(dict(q=q,seed=seed,pat=pat,cut=cut,method=name,**r))
df=pd.DataFrame(rows); df.to_csv('margin_'+'_'.join(sys.argv[1:])+'.csv',index=False)
p=df.pivot_table(index=['q','pat','cut'],columns='method',values='yield_idx')
p['gap_oracle_minus_demand']=p.oracle30-p.demand
print(p.round(3).to_string())
print(df.groupby(['q','method']).yield_idx.mean().unstack().round(3))
