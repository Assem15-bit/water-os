from pathlib import Path
import duckdb, json, hashlib, csv, math
from datetime import timedelta
R=Path(__file__).resolve().parents[1]
B=R/'source'
O=R/'data'; O.mkdir(exist_ok=True)
c=duckdb.connect()
summary={}
for season,crop in [('winter','wheat'),('summer','rice')]:
 p=B/f'model_start_v1_{season}.parquet'
 dates=[x[0] for x in c.execute('SELECT DISTINCT date FROM read_parquet(?) ORDER BY date',[str(p)]).fetchall()]
 target_dates=dates[1:]; n=len(target_dates); ntrain=math.floor(.70*n); nval=math.floor(.15*n)
 rows=[]
 for i,t in enumerate(target_dates):
  split='train' if i<ntrain else ('validation' if i<ntrain+nval else 'test')
  # A one-target-date gap before each later split removes adjacent label overlap.
  if i in (ntrain,ntrain+nval): split='embargo'
  rows.append((crop,t-timedelta(days=1),t,split))
 c.execute('DROP TABLE IF EXISTS split_dates')
 c.execute('CREATE TABLE split_dates(crop VARCHAR,origin_date DATE,target_date DATE,split VARCHAR)')
 c.executemany('INSERT INTO split_dates VALUES(?,?,?,?)',rows)
 with (O/f'{crop}_date_splits.csv').open('w') as f:
  w=csv.writer(f);w.writerow(['crop','origin_date','target_date','split']);w.writerows(rows)
 c.read_parquet(str(p)).create_view('src',replace=True)
 query='''WITH paired AS (SELECT *, lead(date) OVER w AS target_date,
 lead(water_requirement_mm_day) OVER w AS target_reference_etc_mm_day
 FROM src WINDOW w AS (PARTITION BY field_id ORDER BY date))
 SELECT o.field_id, o.date AS origin_date, o.target_date,
 s.split, o.crop_name, o.latitude, o.longitude,
 o.temperature AS origin_temperature_c, o.tmax_c AS origin_tmax_c,
 o.tmin_c AS origin_tmin_c, o.humidity AS origin_humidity_pct,
 o.rainfall AS origin_rainfall_mm, o.wind_speed AS origin_wind_speed_m_s,
 o.solar_radiation AS origin_solar_radiation_mj_m2_day,
 o.days_since_planting AS origin_days_since_planting,
 o.water_requirement_mm_day AS origin_reference_etc_mm_day,
 o.target_reference_etc_mm_day
 FROM paired o JOIN split_dates s ON s.origin_date=o.date AND s.target_date=o.target_date
 WHERE s.split!='embargo' '''
 # Source-derived labels are generated reference ETc, not independent observations.
 out=str(O/f'{crop}_next_day_reference.parquet')
 existing=Path(out)
 if not existing.exists() or existing.stat().st_size==0:
  c.execute('COPY ('+query+") TO ? (FORMAT PARQUET, COMPRESSION ZSTD)",[out])
 counts=c.execute('SELECT split,count(*),count(distinct target_date),min(target_date),max(target_date) FROM read_parquet(?) GROUP BY split ORDER BY min(target_date)',[out]).fetchall()
 violations=c.execute('SELECT count(*) FROM read_parquet(?) WHERE target_date!=origin_date+INTERVAL 1 DAY OR target_reference_etc_mm_day IS NULL OR origin_reference_etc_mm_day IS NULL',[out]).fetchone()[0]
 duplicates=c.execute('SELECT count(*)-count(DISTINCT (field_id,target_date)) FROM read_parquet(?)',[out]).fetchone()[0]
 identity=c.execute('SELECT max(abs(water_requirement_mm_day-kc_coefficient*et0_mm_day)) FROM src').fetchone()[0]
 origin_weather_patterns=c.execute('SELECT count(DISTINCT (temperature,tmax_c,tmin_c,humidity,rainfall,wind_speed,solar_radiation)) FROM src').fetchone()[0]
 assert violations==0 and duplicates==0 and identity<1e-12
 summary[crop]={'source_rows':c.execute('SELECT count(*) FROM src').fetchone()[0], 'source_dates':len(dates),'distinct_raw_weather_vectors':origin_weather_patterns,'target_formula_max_error':identity,'pair_violations':violations,'duplicate_pairs':duplicates,'splits':[{'split':r[0],'rows':r[1],'target_dates':r[2],'first_target':str(r[3]),'last_target':str(r[4])} for r in counts], 'excluded_boundary_target_dates':[str(r[2]) for r in rows if r[3]=='embargo']}
(R/'audit.json').write_text(json.dumps(summary,indent=2))
manifest={}
for f in sorted(R.rglob('*')):
 if f.is_file() and f.name!='sha256sums.txt':manifest[str(f.relative_to(R))]=hashlib.sha256(f.read_bytes()).hexdigest()
(R/'sha256sums.txt').write_text(''.join(v+'  '+k+'\n' for k,v in manifest.items()))
print(json.dumps(summary,indent=2))
