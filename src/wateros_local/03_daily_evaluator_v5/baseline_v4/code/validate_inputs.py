from pathlib import Path
import duckdb,pandas as pd,numpy as np,json,hashlib
R=Path(__file__).resolve().parents[1];c=duckdb.connect();c.execute('SET threads=1'); results={}
def check(name,v):
 results[name]=bool(v)
 assert v,name
f=c.execute('select * from read_parquet(?)',[str(R/'data/field_to_zone.parquet')]).df();z=pd.read_csv(R/'data/zones.csv');q=c.execute('select * from read_parquet(?)',[str(R/'data/zone_daily_forcing.parquet')]).df();b=c.execute('select * from read_parquet(?)',[str(R/'data/shared_water_budget.parquet')]).df();conf=pd.read_csv(R/'config/scenario_config.csv');eff=pd.read_csv(R/'data/irrigation_efficiency.csv');ky=pd.read_csv(R/'reference/deficit_yield_reference.csv');states=pd.read_csv(R/'data/soil_water_state_initial.csv');policy=json.loads((R/'config/policy_pending.json').read_text())
check('fields_unique_60414',len(f)==60414 and f.field_id.is_unique)
check('two_cases_six_zones_each',z.groupby('case_id').size().to_dict()=={'rice':6,'wheat':6})
check('all_field_zone_foreign_keys',set(f.zone_id)==set(z.zone_id))
check('all_efficiency_foreign_keys',set(conf.efficiency_id)==set(eff.efficiency_id))
check('shared_budget_has_no_zone_rows','zone_id' not in b.columns)
check('no_negative_flows',np.isfinite(b.inflow_m3).all() and (b.inflow_m3>=0).all())
check('budget_scenarios_match',set(b.scenario_id)==set(conf.scenario_id))
check('budget_primary_key',not b.duplicated(['scenario_id','date']).any())
check('forcing_primary_key',not q.duplicated(['zone_id','date']).any())
check('forcing_area_volume_identity',np.allclose(q.etc_m3,q.etc_mm*q.area_ha*10,rtol=1e-12))
check('area_sum_conserved',np.isclose(z.area_ha.sum(),f.area_ha.sum()))
check('TAW_identity',np.allclose(q.TAW_mm,1000*(q.theta_fc-q.theta_wp)*q.root_depth_m))
qw=q[q.case_id=='wheat'];qr=q[q.case_id=='rice']
check('RAW_wheat_identity',np.allclose(qw.RAW_mm,qw.TAW_mm*qw.p_adjusted))
check('rice_RAW_not_falsely_computed',qr.RAW_mm.isna().all() and qr.p_base.isna().all())
check('case_seasons_do_not_overlap',qw.date.max()<qr.date.min())
check('no_fake_daily_state',len(pd.read_csv(R/'data/soil_water_state_OUTPUT_SCHEMA_ONLY.csv'))==0)
check('seasonal_wheat_reference_verified',len(ky[(ky.crop=='wheat')&(ky.period=='full_season')&(ky.selected_reference==True)&(ky.verified==True)&(ky.ky==1)])==1)
rk=ky[ky.crop=='rice']
check('rice_seasonal_source_value_checked',len(rk)==1 and rk.iloc[0].period=='full_season' and rk.iloc[0].ky==1.35 and bool(rk.iloc[0].verified) and bool(rk.iloc[0].selected_reference) and rk.iloc[0].source_id=='CLIMAAX_RICE_KY')
check('rice_reference_copy_matches',pd.read_csv(R/'data/decision/deficit_yield_reference.csv').equals(ky))
check('rice_verification_scope_not_calibration',rk.iloc[0].verification_scope=='source_value_checked_not_local_calibration' and rk.iloc[0].temporal_application=='ratio_of_full_season_ET_totals_only')
kv=pd.read_csv(R/'config/ky_sensitivity_values.csv')
check('rice_sensitivity_values',np.allclose(kv[kv.crop=='rice'].sort_values('multiplier').ky_value,[1.08,1.35,1.62]))
check('selected_reference_sensitivity_arithmetic',np.allclose(kv.ky_value,kv.ky_reference*kv.multiplier))
check('sensitivity_not_results',kv.results_status.eq('not_run').all())
check('rice_source_in_registry','CLIMAAX_RICE_KY' in set(pd.read_csv(R/'reference/sources.csv').source_id))
check('rice_no_lumped_application_double_count',eff[eff.case_id=='rice'].field_application_efficiency.isna().all() and (eff[eff.case_id=='rice'].application_bookkeeping_factor==1).all())
check('soft_min_and_reserve',policy['minimum_service_constraint_type']=='soft' and policy['reserve_constraint_type']=='soft')
check('no_policy_number_invented',all(policy[k] is None for k in ['minimum_service_fraction','reserve_value','service_penalty_weight','reserve_penalty_weight','source_storage_initial_m3','source_storage_capacity_m3']))
check('all_optimizer_configs_not_runnable',not conf.runnable_optimizer.any())
for _,s in conf.iterrows():
 g=b[b.scenario_id==s.scenario_id]; factors=np.where(g.date>=pd.to_datetime(g.drought_event_date),1-s.supply_shock_fraction,1.)
 check(s.scenario_id+'_shock_arithmetic',np.allclose(g.supply_factor,factors) and np.allclose(g.inflow_m3,g.no_deficit_reference_inflow_m3*factors))
# Confirm reference budgets are shared sums, efficiency-adjusted exactly once.
for _,s in conf.iterrows():
 g=q[q.case_id==s.case_id].copy();e=eff[eff.efficiency_id==s.efficiency_id].iloc[0]
 depth=np.maximum(g.etc_mm-g.rainfall_mm,0)
 if s.case_id=='wheat':depth=depth/e.field_application_efficiency
 else:
  perc=float(s.rice_profile_id.split('_')[-1]);depth=depth+perc+np.where(g.days_since_planting==1,100.,0.)
 expect=(depth*10*g.area_ha/e.conveyance_efficiency).groupby(g.date).sum()
 got=b[b.scenario_id==s.scenario_id].set_index('date')
 check(s.scenario_id+'_shared_reference_recomputed',np.allclose(got.loc[expect.index,'no_deficit_reference_inflow_m3'],expect))
 if s.case_id=='rice':
  pre=g.date.min()-pd.Timedelta(days=1)
  check(s.scenario_id+'_preparation_once',np.isclose(got.loc[pre,'no_deficit_reference_inflow_m3'],200*10*z[z.case_id=='rice'].area_ha.sum()/e.conveyance_efficiency))
# Exact P15A table flags, late profiles and low/base/high ranges.
for path in sorted((R/'data/decision').glob('*')):
 a=c.execute('select * from read_parquet(?)',[str(path)]).df() if path.suffix=='.parquet' else pd.read_csv(path)
 check('provenance_columns_'+path.stem,all(k in a.columns for k in ['source','status','is_synthetic']))
 check('nonempty_provenance_'+path.stem,a.source.notna().all() and a.status.isin(['scenario','verified','needs_verification']).all() and a.is_synthetic.notna().all())
check('three_efficiency_levels',set(eff.efficiency_level)=={'lower','base','upper'})
check('late_season_configs',int((conf.event_day_of_season==121).sum())==12)
check('all_candidate_axes_linked',set(conf.ky_axis_id)=={'ky_multipliers'} and set(conf.minimum_service_axis_id)=={'floor_candidates'})
check('all_selected_execution_false',not conf.selected_for_execution.any())
state=c.execute('select * from read_parquet(?)',[str(R/'data/decision/soil_water_state.parquet')]).df()
check('daily_state_no_ETa_fabrication',state.ETa_mm.isna().all())
check('noninitial_Dr_not_fabricated',state[state.state_value_status=='not_simulated_requires_allocation'].Dr_mm.isna().all())
# Original copied base table equality is byte-for-byte versus expected manifest values.
expected={'model_start_v1_winter.parquet':'', 'model_start_v1_summer.parquet':''}
manifest_path=R/'manifest.json'
if manifest_path.exists():
 manifest=json.loads(manifest_path.read_text())
 for name,digest in manifest['base_input_sha256'].items():check('base_unchanged_'+name,hashlib.sha256((R/'base'/name).read_bytes()).hexdigest()==digest)
# v3: authored specification and parameter-domain checks only, not a dynamic evaluator.
rule=json.loads((R/'config/rice_balance_rule.json').read_text())
check('v3_rule_documented_not_executed',rule['status']=='approved_documented_specification_not_executed' and rule['execution_authorized']==False and rule['implementation_status']=='specification_only_no_dynamic_evaluator_added')
check('v3_fixed_rice_roots',not rule['root_depth_varies'] and rule['effective_root_depth_m']==0.5 and np.allclose(qr.root_depth_m,0.5))
check('v3_soil_parameter_order',((qr.theta_wp<qr.theta_fc)&(qr.theta_fc<qr.theta_sat)).all())
crit=rule['theta_critical_fraction_of_saturation']*qr.theta_sat
check('v3_critical_parameter_domain',((qr.theta_wp<crit)&(crit<qr.theta_sat)).all())
check('v3_proxy_not_FAO_or_dual_Kc',rule['f_ET_status']=='chosen_linear_total_ET_proxy_not_dual_Kc_or_validated_Ks')
check('v3_pond_initial_cap',rule['pond_cap_mm']==100 and rule['initial_pond_mm']==0)
check('v3_residual_loss_exclusion',rule['additional_residual_operational_loss_mm_day']==0 and 'not_measured_zero' in rule['residual_loss_status'])
check('v3_preseason_not_false_closure',rule['preseason_soil_balance_closed']==False and rule['initial_soil']=='saturation_conditioned_synthetic')
check('v3_seepage_reference_unchanged',rule['seepage_reference_mm_day']==[4,6,8])
check('v3_ky_unchanged',rule['seasonal_ky_reference']==1.35 and rule['seasonal_ky_sensitivity']==[1.08,1.35,1.62])
check('v3_no_dynamic_evaluator',not (R/'code/rice_dynamic_model.py').exists())
check('v3_source_records',{'RICE_ET_PARTITION_2025','IRRI_AWD'}.issubset(set(pd.read_csv(R/'reference/sources.csv').source_id)))

# v4: allocation contract checks (specification only, no dynamic evaluator)
ac=json.loads((R/'config/allocation_contract.json').read_text())
check('v4_contract_documented_not_executed',ac['status']=='approved_documented_specification_not_executed' and ac['execution_authorized']==False and ac['implementation_status']=='specification_only_no_dynamic_evaluator_added')
check('v4_storage_deferred_no_numbers',ac['source_storage']['enabled']==False and all(ac['source_storage'][k] is None for k in ['capacity','release_limit','initial_stock','terminal_rule']))
check('v4_reserve_deferred',ac['reserve']['enabled']==False and ac['reserve']['status']=='deferred_not_dropped')
check('v4_policy_pending_still_null',all(policy[k] is None for k in ['source_storage_initial_m3','source_storage_capacity_m3','delivery_capacity_m3_step','reserve_value','minimum_service_fraction']))
check('v4_floor_in_existing_axis',ac['service']['floor_default'] in set(pd.read_csv(R/'config/scenario_axes.csv').query("axis_id=='floor_candidates'").value.astype(float)) and ac['service']['floor_sweep']==[0.5,0.6,0.7])
check('v4_service_soft_physical_hard',ac['service']['constraint_type']=='soft' and ac['service']['physical_water_balance']=='hard')
check('v4_objective_weights',ac['objective']['weighted_default']=={'A_weight':100,'B_weight':10} and ac['objective']['strict_priority_check']['order']==['A','B'] and ac['objective']['ratio_sensitivity_factor']==3)
check('v4_fairness_report_only',ac['fairness']['option']=='F1_report_only' and len(ac['fairness']['measures'])==3)
check('v4_ky_matches_reference',ac['production']['ky']=={'wheat':1.0,'rice':1.35})
check('v4_forecast_past_only',ac['information']['lookahead_days']==7 and ac['information']['decision_cadence_days']==1 and ac['information']['P50_P90']=='not_used')
check('v4_baseline_ids_match_policy_pending',set(policy['baseline_ids'])=={'equal_volume_per_zone','proportional_to_area','proportional_to_forecast_need','simple_rule_based_schedule'} and set(ac['policies'])-{'optimizer'}==set(policy['baseline_ids']))
check('v4_primary_run_count',ac['primary_runs']['count']==2*len(ac['primary_runs']['supply_profiles'])*ac['primary_runs']['policies'] and ac['primary_runs']['executed']==False)
ob=ac['rice_opening_commitments']
Ar=z[z.case_id=='rice'].area_ha.sum();cv=float(eff[eff.efficiency_id=='rice_base'].conveyance_efficiency.iloc[0])
rb=b[b.scenario_id=='rice_base_p6_s0'].sort_values('date')
prep=200*10*Ar/cv/1e6;fill=100*10*Ar/cv/1e6
check('v4_prep_matches_budget_row',np.isclose(prep,rb.no_deficit_reference_inflow_m3.iloc[0]/1e6) and round(prep,1)==ob['reference_base_p6_Mm3']['preparation'])
check('v4_fill_inside_day1_row',round(fill,1)==ob['reference_base_p6_Mm3']['pond_fill'] and fill<rb.no_deficit_reference_inflow_m3.iloc[1]/1e6)
check('v4_opening_total_share',round(prep+fill,1)==ob['reference_base_p6_Mm3']['total'] and round(100*(prep+fill)/(rb.no_deficit_reference_inflow_m3.sum()/1e6),1)==ob['reference_base_p6_Mm3']['share_of_total_budget_percent'])
check('v4_opening_never_shocked',all(np.allclose(b[(b.scenario_id.str.startswith('rice_'))&(b.date<=pd.Timestamp('2025-05-01'))].supply_factor,1.0) for _ in [0]))
sc=ac['scarcity_scope']['percent_cut_of_budget']
def _cut(sid,skip=0):
 x=b[b.scenario_id==sid].sort_values('date').iloc[skip:];return round(100*(1-x.inflow_m3.sum()/x.no_deficit_reference_inflow_m3.sum()),1)
check('v4_scarcity_wheat',all(_cut('wheat_base_p0_'+k)==v for k,v in sc['wheat_base_p0'].items()))
check('v4_scarcity_rice_total',all(_cut('rice_base_p6_'+k)==v for k,v in sc['rice_base_p6_total_budget'].items()))
check('v4_scarcity_rice_ordinary',all(_cut('rice_base_p6_'+k,2)==v for k,v in sc['rice_base_p6_ordinary_supply'].items()))
check('v4_no_dynamic_evaluator_files',not any((R/'code').glob('*dynamic*')) and not any((R/'code').glob('*allocat*')) and not (R/'code/rice_dynamic_model.py').exists())
check('v4_excluded_list_complete',set(['shared_source_storage','soft_reserve','synthetic_head_to_tail_efficiency_gradient','training','optimizer_execution','dynamic_simulation','AWS'])<=set(ac['excluded_not_adopted']))
(R/'docs/independent_validation.json').write_text(json.dumps(results,indent=2))
print('PASS',len(results),'independent integrity assertions. No state/optimizer/model runs.')
