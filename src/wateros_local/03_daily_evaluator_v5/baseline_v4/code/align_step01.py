from pathlib import Path
import pandas as pd,numpy as np,duckdb,json,shutil
R=Path(__file__).resolve().parents[1];c=duckdb.connect();c.execute('SET threads=1');D=R/'data/decision';D.mkdir(exist_ok=True)
def readpq(p):return c.execute('select * from read_parquet(?)',[str(p)]).df()
def savepq(df,p):c.register('write_frame',df);c.execute('COPY write_frame TO ? (FORMAT PARQUET)',[str(p)])
# Add late-season 40% supply shortage, with day121 onset, independently named.
b=readpq(R/'data/shared_water_budget.parquet');conf=pd.read_csv(R/'config/scenario_config.csv');newb=[];newc=[]
for _,row in conf[conf.supply_shock_fraction==.4].iterrows():
 d=row.to_dict();old=d['scenario_id'];d['scenario_id']=old+'_late';d['event_day_of_season']=121;g=b[b.scenario_id==old].copy();season_start=g.date.min()+(pd.Timedelta(days=1) if d['case_id']=='rice' else pd.Timedelta(days=0));event=season_start+pd.Timedelta(days=120);g['scenario_id']=d['scenario_id'];g['drought_event_date']=event;g['supply_factor']=np.where(g.date>=event,.6,1.);g['inflow_m3']=g.no_deficit_reference_inflow_m3*g.supply_factor;newb.append(g);newc.append(d)
b=pd.concat([b]+newb,ignore_index=True);conf=pd.concat([conf,pd.DataFrame(newc)],ignore_index=True)
# Every prepared table gets exact plan-required provenance flags. Per-value caveats remain in schema and lookup sources.
def flags(df,src,status='scenario',synthetic=True):
 df=df.copy();df['source']=src;df['status']=status;df['is_synthetic']=synthetic;return df
b=flags(b,'derived_ETc_plus_reference_components_and_declared_supply_scenario');b['carryover_storage_m3']=np.nan;b['carryover_status']='Step2_output_not_generated';b['source_storage_initial_m3']=np.nan
savepq(b,R/'data/shared_water_budget.parquet');savepq(b,D/'shared_water_budget.parquet')
conf['minimum_service_axis_id']='floor_candidates';conf['reserve_axis_id']='reserve_candidates';conf['ky_axis_id']='ky_multipliers';conf['demand_quantile_axis_id']='future_p50_p90';conf['priority_order_id']='service_then_production_then_soft_reserve';conf['selected_for_execution']=False;conf=flags(conf,'plan_P15A_and_user_agreed_case_design');conf.to_csv(R/'config/scenario_config.csv',index=False);conf.to_csv(D/'scenario_config.csv',index=False)
e=pd.read_csv(R/'data/irrigation_efficiency.csv');e['efficiency_level']=e.efficiency_id.str.split('_').str[-1];e['base_midpoint_status']=np.where(e.efficiency_level=='base','arithmetic_midpoint_scenario_not_measurement','reported_range_endpoint_transferred');e=flags(e,'LOCAL_MESQA_2007')
z=pd.read_csv(R/'data/zones.csv');ez=e.merge(z[['case_id','zone_id']],on='case_id');e.to_csv(R/'data/irrigation_efficiency.csv',index=False);ez.to_csv(D/'irrigation_efficiency.csv',index=False)
k=pd.read_csv(R/'reference/deficit_yield_reference.csv');k['stage']=k.period;k['Ymax_index']=1.;k['source']=k.source_id;k['status']=np.where(k.verified,'verified','needs_verification');k['is_synthetic']=True;k['index_status']='potential_index_not_observed_yield';k.to_csv(R/'reference/deficit_yield_reference.csv',index=False);k.to_csv(D/'deficit_yield_reference.csv',index=False)
q=readpq(R/'data/zone_daily_forcing.parquet');q=flags(q,'derived_base_ETc_FAO56_soil_lookup_and_root_scenario');savepq(q,R/'data/zone_daily_forcing.parquet')
# The daily table is an input-state scaffold. Only the initial state is known by scenario choice.
initial=pd.read_csv(R/'data/soil_water_state_initial.csv');initial=flags(initial,'declared_initial_condition');initial.to_csv(R/'data/soil_water_state_initial.csv',index=False)
state=q[['case_id','zone_id','date','root_depth_m','theta_fc','theta_wp','theta_sat','TAW_mm','RAW_mm','p_adjusted','RAW_status']].copy();state['Dr_mm']=np.nan;state['Ks']=np.nan;state['ETa_mm']=np.nan;state['pond_mm']=np.nan
state['state_value_status']='not_simulated_requires_allocation';state['initial_state_id']=np.where(state.case_id=='wheat','field_capacity','saturated_unponded')
first=state.groupby('zone_id').date.transform('min')==state.date
state.loc[first&(state.case_id=='wheat'),'Dr_mm']=0.;state.loc[first&(state.case_id=='wheat'),'Ks']=1.;state.loc[first&(state.case_id=='rice'),'pond_mm']=0.;state.loc[first,'state_value_status']='scenario_initial_only'
state=flags(state,'FAO56_reference_parameters_and_explicit_initial_scenario');savepq(state,D/'soil_water_state.parquet')
# Explicit candidate axes, no selected policy and no use of nonexistent p50/p90 values.
axes=[]
for v in [.5,.6,.7]:axes.append(dict(axis_id='floor_candidates',value_id='floor_'+str(int(v*100)),value=v,unit='fraction_ETa_over_ETc',status='scenario',source='plan_P15A_examples_not_selected_policy',is_synthetic=True,available_now=True))
for v in [0.,.1,.2]:axes.append(dict(axis_id='reserve_candidates',value_id='reserve_'+str(int(v*100)),value=v,unit='fraction_shared_period_budget',status='scenario',source='plan_P15A_examples_not_selected_policy',is_synthetic=True,available_now=True))
for v in [.8,1.,1.2]:axes.append(dict(axis_id='ky_multipliers',value_id='ky_'+str(v),value=v,unit='multiplier',status='scenario',source='user_requested_Ky_sensitivity',is_synthetic=True,available_now=True))
for v in ['p50','p90']:axes.append(dict(axis_id='future_p50_p90',value_id=v,value=v,unit='calculated_ETc_prediction_quantile',status='needs_verification',source='future_P11_output_not_available',is_synthetic=True,available_now=False))
pd.DataFrame(axes).to_csv(R/'config/scenario_axes.csv',index=False)
policy=json.loads((R/'config/policy_pending.json').read_text());policy.update({'status':'structure_resolved_by_new_plan_numeric_settings_pending','source':'user_scope_plus_complete_plan_P15A','is_synthetic':True,'priority_order':['minimum_service_with_soft_slack','area_weighted_relative_production','reserve_with_soft_penalty'],'baseline_ids':['equal_volume_per_zone','proportional_to_area','proportional_to_forecast_need','simple_rule_based_schedule'],'critical_stage_floor':None,'critical_stage_crosswalk':None,'baseline_equal_volume_or_per_ha':'separate_baselines_equal_volume_and_area_proportional','baseline_proportional_definition':'forecast_need_proportional','no_numeric_policy_committed':True});(R/'config/policy_pending.json').write_text(json.dumps(policy,indent=2))
# Required flags also present on ancillary generated tables.
for path in [R/'data/rice_water_components.csv',R/'config/ky_sensitivity.csv',R/'data/zones.csv']:
 a=pd.read_csv(path);a=flags(a,'declared_reference_or_scenario_see_dictionary');a.to_csv(path,index=False)
f=readpq(R/'data/field_to_zone.parquet');f=flags(f,'base_attributes_and_provisional_P15A_input_grouping');savepq(f,R/'data/field_to_zone.parquet')
# STATE.md is a maintained stage record, not overwritten by data rebuild.
print('Aligned Step0/1:',len(conf),'input configurations;',len(b),'shared daily budget rows;',len(state),'daily state-input scaffolds; no simulated trajectories')

# v2: rice seasonal source reference and explicit non-probabilistic sensitivity values.
k=pd.read_csv(R/'reference/deficit_yield_reference.csv')
k['verification_scope']=np.where(k.verified,'source_value_checked_not_local_calibration','unresolved')
k['temporal_application']=np.where(k.period=='full_season','ratio_of_full_season_ET_totals_only','stage_reference_not_enabled')
k['transfer_status']=np.where(k.crop=='rice','CLIMAAX_dataset_transfer_not_Egyptian_measurement','existing_reference_unchanged')
k['upstream_attribution_status']=np.where(k.crop=='rice','dataset_cites_FAO33_numeric_rice_value_not_independently_reproduced','existing_source_scope')
k.to_csv(R/'reference/deficit_yield_reference.csv',index=False)
k.to_csv(D/'deficit_yield_reference.csv',index=False)
sens=pd.read_csv(R/'config/ky_sensitivity.csv')
rows=[]
for _,ref in k[(k.period=='full_season') & k.selected_reference].iterrows():
 for _,axis in sens.iterrows():
  rows.append(dict(crop=ref.crop,period='full_season',ky_reference=ref.ky,multiplier=axis.multiplier,ky_value=round(ref.ky*axis.multiplier,8),source_id=ref.source_id,status='scenario',source='selected_reference_times_existing_sensitivity_multiplier',is_synthetic=True,results_status='not_run',interpretation='sensitivity_not_confidence_interval'))
pd.DataFrame(rows).to_csv(R/'config/ky_sensitivity_values.csv',index=False)
summary=json.loads((R/'docs/validation.json').read_text())
summary.update(scenario_configs=len(conf),budget_rows=len(b),stage='after_alignment_v2',rice_Ky_source_reference=1.35,rice_Ky_calibrated_locally=False)
(R/'docs/validation.json').write_text(json.dumps(summary,indent=2))
