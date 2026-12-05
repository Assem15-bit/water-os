import json, os, datetime, boto3
S3=boto3.client('s3'); B=os.environ['DATA_BUCKET']; P=os.environ.get('DATA_PREFIX','site/data/')
_c={}
def load(name):
    if name not in _c: _c[name]=json.loads(S3.get_object(Bucket=B,Key=P+name)['Body'].read())
    return _c[name]
def r2(x): return round(float(x),2)
def r4(x): return round(float(x),4)
def resp(code,obj): return {'statusCode':code,'headers':{'content-type':'application/json','cache-control':'no-store'},'body':json.dumps(obj,ensure_ascii=False)}

def value_summary():
    out={'crops':{}}
    for cr in ('rice','wheat'):
        b=load(f'allocation_{cr}_all_all_all.json')['body']; hm=b['headline_metric']
        ms={m['id']:m for m in b['methods']}
        rules=[m for m in b['methods'] if m['id'] in ('by_area','by_demand')]
        br=max(rules,key=lambda m:m[hm]); lp=ms['LP_rolling']
        same=b['vs_best_rule_same_reservoir']; anyr=b['vs_best_rule_any_reservoir']
        sl=[]
        for sp in (0.5,0.65,0.8):
            for sc in ('none','cut40x20_surprise','cut40x45_surprise'):
                for rs in (0,3,14):
                    try: x=load(f'allocation_{cr}_{sp}_{sc}_{rs}.json')['body']
                    except Exception: continue
                    sl.append({'supply_pct':int(round(sp*100)),'scenario':sc,'reservoir_days':rs,'mean_diff_pts':x['vs_best_rule_same_reservoir']['mean_diff_pts']})
        best=max(sl,key=lambda r:r['mean_diff_pts']) if sl else None; worst=min(sl,key=lambda r:r['mean_diff_pts']) if sl else None
        out['crops'][cr]={'headline_metric':hm,'n_conditions':b['n_conditions'],'optimizer_id':'LP_rolling','best_rule_id':br['id'],
          'optimizer_headline':lp[hm],'best_rule_headline':br[hm],'optimizer_weakest_unit':lp['weakest_unit_pct'],'best_rule_weakest_unit':br['weakest_unit_pct'],
          'mean_diff_pts':same['mean_diff_pts'],'same_reservoir':{k:same[k] for k in('win','tie','loss','n')},
          'any_reservoir':{k:anyr[k] for k in('win','tie','loss','n')},'any_reservoir_mean_diff_pts':anyr['mean_diff_pts'],
          'settings_count':len(sl),'best_setting':best,'worst_setting':worst,'settings_positive':sum(1 for r in sl if r['mean_diff_pts']>0)}
    iv=load('interval_error_summary.json')['body']; rows={(r['crop'],r['horizon_days']):r['error_pct'] for r in iv['rows']}
    out['forecast']={}
    for cr in ('rice','wheat'):
        e=rows[(cr,10)]
        out['forecast'][cr]={'model_error_pct':e['model'],'historical_average_error_pct':e['historical_average'],'persistence_error_pct':e['persistence'],
          'gap_pts':round(e['historical_average']-e['model'],4),'relative_gain_pct':round((e['historical_average']-e['model'])/e['historical_average']*100,1),
          'claim_allowed':bool(iv['claims_allowed']['wheat_vs_historical_average'] if cr=='wheat' else iv['claims_allowed']['rice_10d_vs_historical_average'])}
    return out
def handler(event,ctx=None):
    path=event.get('rawPath','/'); q=event.get('queryStringParameters') or {}
    try:
        man=load('manifest.json'); dv=man['data_version']
        env={'schema_version':'1.0','data_version':dv,'is_simulated':False,'scope':'zone/point-level'}
        if path.endswith('/api/meta'): return resp(200,load('meta.json'))
        if path.endswith('/api/accuracy/day1'): return resp(200,load('day1_accuracy_by_cutoff.json'))
        if path.endswith('/api/accuracy/intervals'): return resp(200,load('interval_error_summary.json'))
        if path.endswith('/api/value'): return resp(200,{**env,'is_simulated':True,'scope':'simulation','kind':'value_summary','body':value_summary()})
        if path.endswith('/api/ask'):
            import ask
            qs=(q.get('q') or '')[:300]
            gk=os.environ.get('GEMINI_API_KEY'); llm_rejected=False
            if gk and not q.get('intent') and qs.strip():
                ip=((event.get('headers') or {}).get('x-forwarded-for','')or'unknown').split(',')[0].strip()
                if ask.rate_ok(ip):
                    crop=q.get('crop','rice') if q.get('crop') in ('rice','wheat') else 'rice'
                    ctx=None
                    try: ctx=ask.full_ctx(load,crop,q.get('zone','central'),q.get('season','2025'),q.get('age','60'))
                    except Exception: ctx=None
                    res=ask.llm_full(qs,ctx,gk) if ctx else None
                    if res=='REJECT': llm_rejected=True
                    if res and res not in('ERR','REJECT'): return resp(200,{**env,'kind':'ask','body':{'answer_key':None,'text':res[0],'llm':True,'facts':res[1],'refused':False}})
            intent=ask.pick(q.get('q',''),q.get('intent'),2 if llm_rejected else 1)
            if not intent: return resp(200,{**env,'kind':'ask','body':{'answer_key':None,'facts':[],'refused':True}})
            p={'crop':q.get('crop','rice')}
            if intent=='forecast_total':
                p['replay']=json.loads(handler({'rawPath':'/api/replay','queryStringParameters':{k:q[k] for k in ('crop','zone','season','age')}})['body'])
            key,facts=ask.build(intent,load,p)
            return resp(200,{**env,'kind':'ask','body':{'answer_key':key,'facts':facts,'refused':False}})
        if path.endswith('/api/pipeline'): return resp(200,load('pipeline.json'))
        if path.endswith('/api/allocation'):
            crop=q.get('crop','rice'); sup=q.get('supply','all'); sc=q.get('scenario','all'); res=q.get('reservoir','all')
            if crop not in('rice','wheat') or sup not in('all','0.5','0.65','0.8') or sc not in('all','none','cut40x20_surprise','cut40x45_surprise') or res not in('all','0','3','14'): return resp(400,{'error':'bad filter'})
            return resp(200,load(f'allocation_{crop}_{sup}_{sc}_{res}.json'))
        if path.endswith('/api/replay'):
            try: season,age=int(q['season']),int(q['age'])
            except ValueError: return resp(400,{'error':'season and age must be whole numbers'})
            crop,zone=q['crop'],q['zone']
            if crop not in('rice','wheat') or zone not in('central','north','east','south'): return resp(400,{'error':'bad crop or zone'})
            d=load(f'replay_{crop}_{season}_{zone}.json')
            it=next((i for i in d['issues'] if i['age']==age),None)
            if not it: return resp(404,{'error':'no issue day with 10 days ahead for this age'})
            M=lambda x:'svr_day1_residual_on_persistence' if x==0 else 'historical_average_plus_decayed_day1_anomaly'
            days=[{'horizon_day':k+1,'age':it['ages'][k],'date':it['dates'][k],'forecast_etc_mm_per_day':r2(it['fc'][k]),'forecast_method':M(k),'historical_average_mm_per_day':r2(it['hist'][k]),'persistence_mm_per_day':r2(it['pers']),'observed_etc_mm_per_day':r2(it['obs'][k]),'interval':None} for k in range(10)]
            def tot(H):
                f=sum(it['fc'][:H]); o=sum(it['obs'][:H]); h=sum(it['hist'][:H])
                return {'horizon_days':H,'forecast_total_mm':r4(f),'historical_average_total_mm':r4(h),'persistence_total_mm':r4(H*it['pers']),'observed_total_mm':r4(o),'abs_error_pct_of_observed':round(abs(f-o)/o*100,1),'interval':None,'interval_calibrated_for':'day1_only'}
            return resp(200,{**env,'generated_at':datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None).isoformat()+'Z','kind':'replay_forecast','units':{'etc':'mm/day','totals':'mm/interval','error':'percent'},
              'model_version':{'id':f'svr_h1_{crop}_cutoff{season}','cutoff_season':season},'body':{'crop':crop,'zone':zone,'season_id':season,'issue_date':it['date'],'issue_age':age,'days':days,'totals':[tot(7),tot(10)]}})
        return resp(404,{'error':'unknown route'})
    except KeyError as e: return resp(400,{'error':'missing parameter '+str(e)})
    except Exception as e: return resp(500,{'error':'server error'})
