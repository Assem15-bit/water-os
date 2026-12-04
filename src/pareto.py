import wo2, pandas as pd, sys
case=sys.argv[1]; seed=int(sys.argv[2]); q=0.8; C=3
d=wo2.make_design(seed,case=case); rows=[]
conds=[('none',0,0,0,True),('cut40x20_known',0.4,20,70,True),('cut40x45_surprise',0.4,45,70,False)]
for pat in ['cont','rot10']:
  for name,cut,cl,cs,known in conds:
    for m,pol,info,H,fl in [('by_area','area',None,0,0),('by_demand','demand',None,0,0)]+[(f'MPC_alpha{f}','mpc','svr',10,f) for f in [0,0.1,1,5,25]]:
        r=wo2.simulate(d,pol,info,H,C,q,pat,cut,cs,cl,known=known,alpha=(fl if pol=='mpc' else 1.0))
        rows.append(dict(case=case,seed=seed,pattern=pat,scenario=name,method=m,floor=fl,**r))
pd.DataFrame(rows).to_csv(f'pareto_{case}_{seed}.csv',index=False); print('done',case,seed,len(rows))
