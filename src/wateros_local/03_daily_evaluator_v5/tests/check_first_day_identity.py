"""Bounded FIRST DAY identity checks only. No policy or season runs.
Requires duckdb + pandas only for reading unchanged baseline tables.
"""
import csv
import json
from pathlib import Path
from math import fsum
import duckdb
from evaluator.daily import Soil, State, rice_opening, source_day
from evaluator.day import Zone, evaluate_day

R = Path(__file__).resolve().parents[1]
B = R/'baseline_v4'
con = duckdb.connect()
forcing = con.execute('SELECT * FROM read_parquet(?)', [str(B/'data/zone_daily_forcing.parquet')]).df()
budget = con.execute('SELECT * FROM read_parquet(?)', [str(B/'data/shared_water_budget.parquet')]).df()
checks = {}
records = []
for crop, scenario in [('wheat','wheat_base_p0_s0'), ('rice','rice_base_p6_s0')]:
    rows = forcing[forcing.case_id == crop]
    rows = rows[rows.date == rows.date.min()].sort_values('zone_id')
    flow = budget[budget.scenario_id == scenario].sort_values('date')
    day = rows.date.min()
    supply = float(flow[flow.date == day].inflow_m3.iloc[0])
    zones, alloc, fills = {}, {}, {}
    prep_total = 0.0
    for row in rows.itertuples():
        soil = Soil(row.theta_wp, row.theta_fc, row.theta_sat)
        if crop == 'wheat':
            state = State(soil.capacity(row.root_depth_m, row.theta_fc), 0, row.root_depth_m)
            application = .68035
            alloc[row.zone_id] = max(0, row.etc_mm-row.rainfall_mm)*10*row.area_ha/(.811*application)
        else:
            opening = rice_opening(soil, area_ha=row.area_ha, conveyance_efficiency=.811,
                preparation_source_m3=200*10*row.area_ha/.811,
                pond_fill_source_m3=100*10*row.area_ha/.811)
            state = opening['state']
            application = 1.0
            fills[row.zone_id] = opening['pond_fill_charge_m3']
            prep_total += opening['preparation_charge_m3']
            alloc[row.zone_id] = (max(0, row.etc_mm-row.rainfall_mm)+6)*10*row.area_ha/.811
        zones[row.zone_id] = Zone(crop, row.area_ha, soil, state, row.etc_mm,
            row.rainfall_mm, .811, application, row.root_depth_m,
            row.p_adjusted if crop == 'wheat' else None)
    # This fixture is prescribed arithmetic, NOT a baseline allocation policy.
    # Reconcile machine rounding to authoritative total on the last zone only.
    # Difference is recorded explicitly and checked below, never used as gain.
    last = list(alloc)[-1]
    delta = supply-fsum(alloc.values())-fsum(fills.values())
    assert abs(delta) < 1e-5, (crop,delta)
    checks[crop+'_first_day_reference_reconstructed'] = True
    alloc[last] += delta
    # Ensure exact floating comparison cannot overdraw the source by one ULP.
    # A tiny unused amount is left, explicitly reported, not credited later.
    import math
    while fsum(alloc.values())+fsum(fills.values()) > supply:
        alloc[last] = math.nextafter(alloc[last], 0.0)
    out = evaluate_day(supply,zones,alloc,rice_fill_m3=fills)
    assert abs(out['crop_period_residual_m3']) < 1e-5
    for name, z in zones.items():
        flux = out['zones'][name]['fluxes']
        assert abs(flux.eta_mm-z.etc_mm) < 1e-8
        assert abs(flux.balance_residual_mm) < 1e-8
    checks[crop+'_six_zone_first_day_full_ET_identity'] = True
    if crop == 'rice':
        prep_inflow = float(flow[flow.date < day].inflow_m3.sum())
        assert abs(prep_inflow-prep_total) < 1e-5
        checks['rice_preparation_separate_cost_reconstructed'] = True
        checks['rice_fill_included_once_in_day1_supply'] = True
    records.append(dict(crop=crop,date=str(day.date()),zones=len(zones),
        fixture='prescribed_first_day_zero_shock_budget_identity_not_policy',
        source_inflow_m3=supply,first_day_fill_m3=fsum(fills.values()),
        preparation_prior_cost_m3=prep_total,rounding_reconciliation_m3=delta,
        unused_m3=out['source']['unused_m3'],
        crop_period_residual_m3=out['crop_period_residual_m3']))
result = dict(status='passed', scope='12_zone_days_only_not_full_season_or_policy_comparison',
              checks=checks,records=records)
(R/'verification/first_day_identity.json').write_text(json.dumps(result,indent=2))
print(json.dumps(result,indent=2))
