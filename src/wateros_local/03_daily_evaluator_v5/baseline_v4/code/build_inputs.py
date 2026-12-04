from pathlib import Path
import pandas as pd, numpy as np, duckdb, json, hashlib, shutil
ROOT=Path(__file__).resolve().parents[1]
c=duckdb.connect();c.execute('SET threads=1')
f=c.execute('select * from read_parquet(?)',[str(ROOT/'base/source_fields.parquet')]).df()
f['area_ha']=f.area_ha.astype(float)
# Deterministic six location-based bins per case. Not physical canal service districts.
f['case_id']=f.season.map({'Winter':'wheat','Summer':'rice'})
f['zone_id']=''
for case,ix in f.groupby('case_id').groups.items():
 ordered=f.loc[ix].sort_values(['longitude','latitude','field_id']).index
 for i,ids in enumerate(np.array_split(ordered,6),1):f.loc[ids,'zone_id']=case+'_Z'+str(i)
f['texture_sum_pct']=f.clay_pct+f.sand_pct+f.silt_pct
f['clay_normalized']=100*f.clay_pct/f.texture_sum_pct
# All input pixels fall in loam/clay-loam portion of USDA triangle.
f['texture_class']=np.where(f.clay_normalized>=27,'clay_loam','loam')
assert ((f.sand_pct>=29)&(f.sand_pct<45)&(f.silt_pct<50)&(f.clay_pct<40)).all()
f['theta_fc']=f.texture_class.map({'loam':.25,'clay_loam':.32})
f['theta_wp']=f.texture_class.map({'loam':.12,'clay_loam':.15})
f['theta_sat']=f.texture_class.map({'loam':.47,'clay_loam':.46})
f['soil_parameter_source_id']=np.where(f.texture_class=='loam','FAO56_T19_MIDPOINT','MPCA_TEXTURE_TABLE')
f['soil_parameter_status']='texture_lookup_approximation_not_measured'
f['zone_status']='deterministic_longitude_bins_not_canal_areas'
f['area_status']='team_simulated'
c.register('field_frame',f); c.execute('COPY field_frame TO ? (FORMAT PARQUET)',[str(ROOT/'data/field_to_zone.parquet')])
# Zone hydraulic equivalents preserve area-weighted water capacities; not averaged textures reclassified.
z=[]
for (case,zone),g in f.groupby(['case_id','zone_id']):
 d={'case_id':case,'zone_id':zone,'n_fields':len(g),'area_ha':g.area_ha.sum()}
 for k in ['latitude','longitude','clay_pct','sand_pct','silt_pct','theta_fc','theta_wp','theta_sat']:d[k]=np.average(g[k],weights=g.area_ha)
 d['data_source']='computed_from_simulated_area_and_approximate_texture_parameters';z.append(d)
z=pd.DataFrame(z);z.to_csv(ROOT/'data/zones.csv',index=False)
forcing=[]
for case,season in [('wheat','winter'),('rice','summer')]:
 df=c.execute('''select f.zone_id,b.date,max(b.days_since_planting) days_since_planting,max(b.growth_stage) growth_stage,
 max(b.rainfall) rainfall_mm,sum(b.water_requirement_mm_day*f.area_ha)/sum(f.area_ha) etc_mm,
 sum(b.water_requirement_m3_ha_day*f.area_ha) etc_m3,sum(f.area_ha) area_ha
 from read_parquet(?) b join read_parquet(?) f using(field_id)
 group by f.zone_id,b.date order by f.zone_id,b.date''',[str(ROOT/f'base/model_start_v1_{season}.parquet'),str(ROOT/'data/field_to_zone.parquet')]).df()
 df['case_id']=case
 df['root_depth_m']=np.minimum(.3+(df.days_since_planting-1)/94*1.2,1.5) if case=='wheat' else .5
 df['root_depth_status']='scenario_curve_not_observed' if case=='wheat' else 'scenario_fixed_low_end_FAO56_T22'
 df=df.merge(z[['zone_id','theta_fc','theta_wp','theta_sat']],on='zone_id')
 df['TAW_mm']=1000*(df.theta_fc-df.theta_wp)*df.root_depth_m
 df['p_base']=.55 if case=='wheat' else np.nan
 df['p_adjusted']=np.clip(df.p_base+.04*(5-df.etc_mm),.1,.8) if case=='wheat' else np.nan
 df['RAW_mm']=df.p_adjusted*df.TAW_mm
 df['RAW_status']='FAO56_wheat_p_adjusted' if case=='wheat' else 'pending_paddy_saturation_specific_stress_mapping'
 df['effective_rain_status']='raw_rain_for_state_balance_not_all_effective_observation'
 forcing.append(df)
forcing=pd.concat(forcing,ignore_index=True); c.register('forcing_frame',forcing); c.execute('COPY forcing_frame TO ? (FORMAT PARQUET)',[str(ROOT/'data/zone_daily_forcing.parquet')])
initial=[]
for _,q in z.iterrows():
 b=forcing[forcing.zone_id==q.zone_id].iloc[0]
 for state in (['field_capacity','half_TAW_depleted'] if q.case_id=='wheat' else ['saturated_unponded']):
  dr=0. if state=='field_capacity' else (.5*b.TAW_mm if state=='half_TAW_depleted' else np.nan)
  initial.append(dict(case_id=q.case_id,zone_id=q.zone_id,initial_state_id=state,date=b.date,Dr_mm=dr,TAW_mm=b.TAW_mm,RAW_mm=b.RAW_mm,theta_initial=(q.theta_fc-dr/(1000*b.root_depth_m)) if q.case_id=='wheat' else q.theta_sat,pond_initial_mm=0.,data_source='simulated_initial_condition',not_daily_trajectory=True))
pd.DataFrame(initial).to_csv(ROOT/'data/soil_water_state_initial.csv',index=False)
# Source-table references are independent alternatives, not claimed measurements of these zones.
e=[]
for level,conv,app in [('lower',.7864,.5581),('base',.811,.68035),('upper',.8356,.8026)]:
 for case in ['wheat','rice']:
  e.append(dict(efficiency_id=case+'_'+level,case_id=case,conveyance_efficiency=conv,conveyance_boundary='selected_mesqa_upstream_to_field_inlet_scenario',field_application_efficiency=app if case=='wheat' else np.nan,application_bookkeeping_factor=app if case=='wheat' else 1.,application_status='local_study_range_transferred_scenario' if case=='wheat' else 'explicit_paddy_balance_no_second_lumped_percolation_loss',source_id='LOCAL_MESQA_2007',data_source='literature_bounded_scenario',rice_unmodelled_application_losses='pending_separate_component_estimate' if case=='rice' else 'not_applicable'))
pd.DataFrame(e).to_csv(ROOT/'data/irrigation_efficiency.csv',index=False)
# Preparatory rice demand is explicit, not folded into ETc. SAT charged before season.
rice=[]
for perc in [4.,6.,8.]:
 for _,q in z[z.case_id=='rice'].iterrows():
  first=forcing[forcing.zone_id==q.zone_id].date.min()
  rice.append(dict(component_profile_id='rice_perc_'+str(int(perc)),zone_id=q.zone_id,case_id='rice',land_prep_date=first-pd.Timedelta(days=1),saturation_charge_mm=200.,initial_pond_charge_date=first,initial_pond_charge_mm=100.,percolation_seepage_mm_day=perc,pond_target_mm=100.,source_id='FAO_RICE_MANUAL',data_source='generic_reference_scenario_not_local_measurement',timing_status='scenario_event_dates',maintenance_pond_charge_mm_day=0.,accounting_note='layer_once_percolation_daily_no_additional_daily_pond_refill_term'))
pd.DataFrame(rice).to_csv(ROOT/'data/rice_water_components.csv',index=False)
configs=[];budgets=[]
for case in ['wheat','rice']:
 for level,conv,app in [('lower',.7864,.5581),('base',.811,.68035),('upper',.8356,.8026)]:
  for perc in ([0.] if case=='wheat' else [4.,6.,8.]):
   base=forcing[forcing.case_id==case].copy()
   base['rootzone_planning_net_mm']=np.maximum(base.etc_mm-base.rainfall_mm,0)
   base['field_inlet_reference_mm']=base.rootzone_planning_net_mm/app if case=='wheat' else base.rootzone_planning_net_mm+perc+np.where(base.days_since_planting==1,100.,0.)
   daily=(base.field_inlet_reference_mm*10*base.area_ha/conv).groupby(base.date).sum()
   if case=='rice':daily.loc[base.date.min()-pd.Timedelta(days=1)]=200*10*z[z.case_id=='rice'].area_ha.sum()/conv
   daily=daily.sort_index()
   for shock in [0.,.2,.4]:
    sid=f'{case}_{level}_p{int(perc)}_s{int(100*shock)}'
    event=base.date.min()+pd.Timedelta(days=60)
    for date,ref in daily.items():
     factor=1-shock if date>=event else 1.
     budgets.append(dict(scenario_id=sid,case_id=case,date=date,no_deficit_reference_inflow_m3=ref,inflow_m3=ref*factor,supply_factor=factor,drought_event_date=event,data_source='simulated_reference_ETc_based_planning_inflow',budget_boundary='selected_mesqa_upstream',shared_budget=True,soil_refill_in_reference=False,rice_preparation_included=case=='rice',availability_is_observed=False))
    configs.append(dict(scenario_id=sid,case_id=case,efficiency_id=case+'_'+level,rice_profile_id='rice_perc_'+str(int(perc)) if case=='rice' else None,supply_shock_fraction=shock,event_day_of_season=61,policy_id='policy_pending_v2',initial_state_id='field_capacity' if case=='wheat' else 'saturated_unponded',objective='area_weighted_relative_production_with_soft_service_and_reserve',runnable_optimizer=False))
budget_frame=pd.DataFrame(budgets);c.register('budget_frame',budget_frame);c.execute('COPY budget_frame TO ? (FORMAT PARQUET)',[str(ROOT/'data/shared_water_budget.parquet')])
pd.DataFrame(configs).to_csv(ROOT/'config/scenario_config.csv',index=False)
ky=[]
for crop,value,src,selected in [('wheat',1.,'FAO_IAEA_T1',True),('wheat',1.05,'FAO56_T24',False),('rice',1.35,'CLIMAAX_RICE_KY',True)]:
 ky.append(dict(crop=crop,period='full_season',ky=value,source_id=src,verified=value is not None,selected_reference=selected,status='literature_reference_not_local_calibration' if value is not None else 'not_verified_do_not_run_yield_comparison'))
for stage,val in [('initial',.2),('development',.6),('mid',.5),('late',None)]:
 ky.append(dict(crop='wheat',period='source_stage_'+stage,ky=val,source_id='FAO_IAEA_T1',verified=val is not None,selected_reference=False,status='source_stage_crosswalk_and_combination_not_approved_for_run'))
pd.DataFrame(ky).to_csv(ROOT/'reference/deficit_yield_reference.csv',index=False)
pd.DataFrame([dict(ky_sensitivity_id=s,multiplier=v,data_source='user_requested_sensitivity',results_status='not_run') for s,v in [('ky_minus20',.8),('ky_base',1.),('ky_plus20',1.2)]]).to_csv(ROOT/'config/ky_sensitivity.csv',index=False)
policy={'policy_id':'policy_pending_v2','minimum_service_constraint_type':'soft','reserve_constraint_type':'soft','minimum_service_fraction':None,'reserve_definition':None,'reserve_value':None,'service_penalty_weight':None,'reserve_penalty_weight':None,'normalization':None,'source_storage_initial_m3':None,'source_storage_capacity_m3':None,'delivery_capacity_m3_step':None,'horizon_days':None,'replan_days':None,'terminal_storage_rule':None,'baseline_equal_volume_or_per_ha':None,'baseline_proportional_definition':None,'fairness_metrics':['minimum_zone_relative_production','unweighted_zone_gini_relative_production','area_weighted_relative_production'],'status':'requires_optimizer_v2_contract_not_supplied','no_numeric_policy_committed':True}
(ROOT/'config/policy_pending.json').write_text(json.dumps(policy,indent=2))
# Derived daily states and model intervals deliberately have no made-up rows.
pd.DataFrame(columns=['scenario_id','date','zone_id','Dr_mm','TAW_mm','RAW_mm','pond_mm','ETa_mm','allocation_m3','relative_production_index']).to_csv(ROOT/'data/soil_water_state_OUTPUT_SCHEMA_ONLY.csv',index=False)
checks={'fields':len(f),'zones':len(z),'forcing_rows':len(forcing),'scenario_configs':len(configs),'budget_rows':len(budgets),'all_fields_assigned_once':bool(f.field_id.is_unique),'soil_fc_gt_wp':bool((f.theta_fc>f.theta_wp).all()),'soil_sat_gt_fc':bool((f.theta_sat>f.theta_fc).all()),'forcing_unique_zone_date':not forcing.duplicated(['zone_id','date']).any(),'all_scenario_budget_dates_unique':not pd.DataFrame(budgets).duplicated(['scenario_id','date']).any(),'area_conserved':bool(np.isclose(f.area_ha.sum(),z.area_ha.sum())),'nonnegative_inflow':bool((pd.DataFrame(budgets).inflow_m3>=0).all()),'zone_soil_texture_counts':f.texture_class.value_counts().to_dict(),'output_trajectories_generated':False,'optimizer_runs':0,'training_runs':0,'readiness':'PREPARED_INPUTS_WITH_EXPLICIT_BLOCKERS_NOT_EXECUTION_COMPLETE'}
assert all(checks[k] for k in ['all_fields_assigned_once','soil_fc_gt_wp','soil_sat_gt_fc','forcing_unique_zone_date','all_scenario_budget_dates_unique','area_conserved','nonnegative_inflow'])
(ROOT/'docs/validation.json').write_text(json.dumps(checks,indent=2,default=lambda x:bool(x)))
print(json.dumps(checks,indent=2))
