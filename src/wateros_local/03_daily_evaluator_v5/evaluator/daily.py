"""Pure daily accounting, not a policy, optimizer, forecast or season runner.
Depths mm; areas ha; source volumes m3. See docs/IMPLEMENTATION.md.
"""
from dataclasses import dataclass, asdict
from math import isfinite, fsum
from typing import Mapping, Sequence

TOL = 1e-9  # numerical acceptance only, never a hidden water flux


def number(x, name, low=0.0, high=None):
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not isfinite(x):
        raise ValueError(f'{name}: finite number required')
    if x < low or (high is not None and x > high):
        raise ValueError(f'{name}: outside bounds')
    return float(x)


def close_balance(residual, scale):
    if abs(residual) > TOL * max(1.0, scale):
        raise ArithmeticError(f'unclosed balance: {residual}')


@dataclass(frozen=True)
class Soil:
    theta_wp: float
    theta_fc: float
    theta_sat: float

    def __post_init__(self):
        for k, v in asdict(self).items():
            number(v, k, high=1.0)
        if not 0 <= self.theta_wp < self.theta_fc < self.theta_sat <= 1:
            raise ValueError('require WP < FC < SAT')

    def capacity(self, depth, theta):
        number(depth, 'root depth')
        if depth == 0:
            raise ValueError('positive root depth required')
        return 1000 * depth * (theta - self.theta_wp)


@dataclass(frozen=True)
class State:
    soil_mm: float  # above wilting point, not total liquid water
    pond_mm: float
    root_depth_m: float


@dataclass(frozen=True)
class Fluxes:
    state: State
    irrigation_mm: float
    rain_mm: float
    root_domain_transfer_mm: float
    eta_mm: float
    seepage_mm: float
    spill_mm: float
    drainage_mm: float
    et_factor: float
    balance_residual_mm: float


def rice_step(state, soil, *, irrigation_mm, rain_mm, etc_mm,
              seepage_reference_mm, pond_cap_mm=100.0):
    """Approved rice update: wet, spill, ET, then bounded seepage.

    The conditioned saturated start is created only by rice_opening(). Fixed
    0.5 m roots and 0.8 SAT threshold are from the v4 rice specification.
    """
    for k, v in dict(irrigation=irrigation_mm, rain=rain_mm, etc=etc_mm,
                     seepage=seepage_reference_mm, cap=pond_cap_mm).items():
        number(v, k)
    if state.root_depth_m != 0.5:
        raise ValueError('rice rule requires fixed 0.5 m roots')
    bsat = soil.capacity(0.5, soil.theta_sat)
    bfc = soil.capacity(0.5, soil.theta_fc)
    bcrit = soil.capacity(0.5, 0.8 * soil.theta_sat)
    if not 0 < bcrit < bsat:
        raise ValueError('invalid rice critical threshold')
    number(state.soil_mm, 'rice soil', high=bsat)
    number(state.pond_mm, 'rice pond', high=pond_cap_mm)
    if state.pond_mm > 0 and abs(state.soil_mm - bsat) > TOL:
        raise ValueError('pond requires saturated soil')
    water = state.soil_mm + state.pond_mm + irrigation_mm + rain_mm
    b = min(water, bsat)
    h = min(max(0.0, water - bsat), pond_cap_mm)
    spill = max(0.0, water - bsat - pond_cap_mm)
    factor = min(1.0, b / bcrit)
    eta = min(factor * etc_mm, b + h)
    from_h = min(h, eta)
    h -= from_h
    b -= eta - from_h
    seepage = min(seepage_reference_mm, h + max(0.0, b - bfc))
    from_h = min(h, seepage)
    h -= from_h
    b -= seepage - from_h
    residual = state.soil_mm + state.pond_mm + irrigation_mm + rain_mm - eta - seepage - spill - b - h
    close_balance(residual, water)
    return Fluxes(State(b, h, 0.5), irrigation_mm, rain_mm, 0.0,
                  eta, seepage, spill, 0.0, factor, residual)


def wheat_step(state, soil, *, root_depth_m, irrigation_mm, rain_mm,
               etc_mm, p_adjusted, subsoil_theta=None):
    """FC bucket, beginning-of-day wetting, named excess drainage, then ET.

    Root growth REQUIRES explicit moisture of newly explored soil. There is
    no default. Transfer is an expansion of the accounting domain, not water
    delivered from the source. Shrinking roots are unsupported, not clipped.
    """
    for k, v in dict(irrigation=irrigation_mm, rain=rain_mm, etc=etc_mm).items():
        number(v, k)
    number(p_adjusted, 'p', high=1.0)
    if not 0 < p_adjusted < 1:
        raise ValueError('p must be strictly between 0 and 1')
    old_cap = soil.capacity(state.root_depth_m, soil.theta_fc)
    new_cap = soil.capacity(root_depth_m, soil.theta_fc)
    number(state.soil_mm, 'wheat soil', high=old_cap)
    if state.pond_mm != 0:
        raise ValueError('wheat has no pond store')
    delta = root_depth_m - state.root_depth_m
    if delta < 0:
        raise ValueError('root shrinkage requires separate domain-outflow rule')
    transfer = 0.0
    if delta > 0:
        if subsoil_theta is None:
            raise ValueError('root growth requires explicit subsoil_theta')
        number(subsoil_theta, 'subsoil theta', soil.theta_wp, soil.theta_fc)
        transfer = 1000 * delta * (subsoil_theta - soil.theta_wp)
    elif subsoil_theta is not None:
        raise ValueError('subsoil theta supplied without root growth')
    water = state.soil_mm + transfer + irrigation_mm + rain_mm
    drainage = max(0.0, water - new_cap)
    b = min(water, new_cap)
    dr = new_cap - b
    raw = p_adjusted * new_cap
    factor = 1.0 if dr <= raw else b / ((1 - p_adjusted) * new_cap)
    eta = min(etc_mm * factor, b)
    b -= eta
    residual = state.soil_mm + transfer + irrigation_mm + rain_mm - drainage - eta - b
    close_balance(residual, water)
    return Fluxes(State(b, 0.0, root_depth_m), irrigation_mm, rain_mm,
                  transfer, eta, 0.0, 0.0, drainage, factor, residual)


def delivery(source_m3, *, area_ha, conveyance_efficiency,
             application_factor=1.0):
    """Conveyance once, then wheat application if supplied. No rice lump loss."""
    number(source_m3, 'source')
    number(area_ha, 'area')
    if area_ha == 0:
        raise ValueError('positive area required')
    for k, x in [('conveyance', conveyance_efficiency), ('application', application_factor)]:
        number(x, k, high=1.0)
        if x == 0:
            raise ValueError('positive efficiency required')
    inlet = source_m3 * conveyance_efficiency
    net = inlet * application_factor
    return dict(field_inlet_m3=inlet, root_input_m3=net,
                irrigation_mm=net / (10 * area_ha),
                conveyance_loss_m3=source_m3 - inlet,
                application_loss_m3=inlet - net)


def source_day(inflow_m3, allocations: Mapping[str, float], *, fixed_commitments=None):
    """Commitments are inside inflow, never additional free supply.

    Unused is discarded from this source ledger at day end. No source stock
    or carryover argument exists. Reject overspending rather than rescale.
    """
    number(inflow_m3, 'inflow')
    fixed_commitments = {} if fixed_commitments is None else fixed_commitments
    for x in list(allocations.values()) + list(fixed_commitments.values()):
        number(x, 'withdrawal')
    ordinary, fixed = fsum(allocations.values()), fsum(fixed_commitments.values())
    total = ordinary + fixed
    if total > inflow_m3:
        raise ValueError('withdrawals including fixed commitments exceed daily inflow')
    return dict(inflow_m3=inflow_m3, ordinary_m3=ordinary, fixed_m3=fixed,
                total_withdrawal_m3=total, unused_m3=inflow_m3 - total,
                residual_m3=inflow_m3 - total - (inflow_m3 - total))


def rice_opening(soil, *, area_ha, conveyance_efficiency,
                 preparation_source_m3, pond_fill_source_m3):
    """Pure once-only initialization result; no repeated-event side effects.

    Preparation costs 200 mm field-side but is NOT deposited into saturated
    soil. Pond fill must pay 100 mm field-side once. Caller must reserve the
    returned charges in their respective dated source ledgers. No pre-season
    physical closure is claimed. Return the unponded start plus fill as input
    to the first rice_step, rather than gift a 100 mm pond and add it again.
    """
    delivery(0, area_ha=area_ha, conveyance_efficiency=conveyance_efficiency)
    prep = 200.0 * 10 * area_ha / conveyance_efficiency
    fill = 100.0 * 10 * area_ha / conveyance_efficiency
    number(preparation_source_m3, 'preparation source')
    number(pond_fill_source_m3, 'fill source')
    if preparation_source_m3 < prep or pond_fill_source_m3 < fill:
        raise ValueError('conditioned initialization not established: opening commitment unfunded')
    return dict(state=State(soil.capacity(0.5, soil.theta_sat), 0.0, 0.5),
                preparation_charge_m3=prep, pond_fill_charge_m3=fill,
                first_day_fill_mm=delivery(fill, area_ha=area_ha,
                    conveyance_efficiency=conveyance_efficiency)['irrigation_mm'],
                preseason_balance_closed=False)


def seasonal_index(eta: Sequence[float], etc: Sequence[float], *, ky):
    a, c = totals(eta, etc)
    number(ky, 'Ky')
    if c == 0:
        return None
    return max(0.0, min(1.0, 1 - ky * max(0.0, 1 - a / c)))


def totals(eta, etc):
    if len(eta) != len(etc) or len(eta) == 0:
        raise ValueError('nonempty matching ET arrays required')
    for a, c in zip(eta, etc):
        number(c, 'ETc')
        number(a, 'ETa', high=c)
    return fsum(eta), fsum(etc)


def service(eta, etc):
    a, c = totals(eta, etc)
    return None if c == 0 else a / c


def window_metrics(eta_by_zone, etc_by_zone, areas, *, floor=0.6):
    """Evaluate supplied windows only. No forecasts or policy choices."""
    number(floor, 'floor', high=1.0)
    if floor == 0 or not areas or set(areas) != set(eta_by_zone) or set(areas) != set(etc_by_zone):
        raise ValueError('positive floor and matching nonempty zones required')
    for area in areas.values():
        number(area, 'area')
        if area == 0:
            raise ValueError('positive areas required')
    s = {z: service(eta_by_zone[z], etc_by_zone[z]) for z in areas}
    if any(x is None for x in s.values()):
        return dict(service=s, A=None, B=None, objective=None, worst_zone_slack=None,
                    status='undefined_zero_ETc_window')
    total_area = fsum(areas.values())
    slack = {z: max(0, floor - x) / floor for z, x in s.items()}
    a = fsum(areas[z] / total_area * slack[z] for z in areas)
    b = fsum(areas[z] / total_area * (1 - s[z]) for z in areas)
    return dict(service=s, A=a, B=b, objective=100*a+10*b,
                worst_zone_slack=max(slack.values()), status='defined')


def fairness(indices, areas):
    if not indices or set(indices) != set(areas):
        raise ValueError('matching nonempty zones required')
    for z, x in indices.items():
        number(x, 'production index', high=1.0)
        number(areas[z], 'area')
        if areas[z] == 0:
            raise ValueError('positive area required')
    xs = sorted(indices.values())
    n, total = len(xs), fsum(xs)
    # Stated before tests: equal-zero outcomes have Gini=0, not success.
    gini = 0.0 if total == 0 else fsum((2*i-n-1)*x for i, x in enumerate(xs, 1))/(n*total)
    return dict(area_weighted_relative_production=fsum(indices[z]*areas[z] for z in indices)/fsum(areas.values()),
                minimum_zone_relative_production=min(xs), unweighted_zone_gini=gini,
                all_zero=(total == 0), all_zero_gini_convention='0_equal_zero_not_success')
