import os, shutil; HERE=os.path.dirname(os.path.abspath(__file__)); REF=os.path.join(HERE,"reference"); OUTD=os.path.join(HERE,"outputs"); os.makedirs(OUTD,exist_ok=True); os.chdir(OUTD)  # reruns write ONLY to outputs/; reference/ keeps the delivered originals
import pyarrow.parquet as pq, pandas as pd, numpy as np, sys
base=os.path.join(HERE,'..','02_ml_readiness_v1','data','%s_next_day_reference.parquet')
cols=['origin_date','target_date','origin_temperature_c','origin_tmax_c','origin_tmin_c','origin_humidity_pct','origin_rainfall_mm','origin_wind_speed_m_s','origin_solar_radiation_mj_m2_day','origin_days_since_planting','origin_reference_etc_mm_day','target_reference_etc_mm_day']
for crop in ['wheat','rice']:
    f=pq.ParquetFile(base%crop); parts=[]
    for b in f.iter_batches(batch_size=500000,columns=cols):
        d=b.to_pandas()
        d['aerr']=0.0
        parts.append(d.groupby('origin_date').agg(n=('target_date','size'),
            **{c:(c,'mean') for c in cols[2:]}, tgt_min=('target_reference_etc_mm_day','min'),tgt_max=('target_reference_etc_mm_day','max'),
            target_date=('target_date','first'),age_min=('origin_days_since_planting','min'),age_max=('origin_days_since_planting','max')).reset_index())
    a=pd.concat(parts)
    # combine partial: weighted means
    w=a.n
    g=a.groupby('origin_date')
    out=g.apply(lambda x: pd.Series({**{c:np.average(x[c],weights=x.n) for c in cols[2:]},'n':x.n.sum(),'tgt_min':x.tgt_min.min(),'tgt_max':x.tgt_max.max(),'target_date':x.target_date.iloc[0],'age_min':x.age_min.min(),'age_max':x.age_max.max()}),include_groups=False).reset_index()
    out.to_csv(f'regenerated_daily_{crop}.csv',index=False); print(crop,len(out),out.n.min(),out.n.max(),(out.age_max-out.age_min).max(),(out.tgt_max-out.tgt_min).max())
