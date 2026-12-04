"""One-day source-to-field evaluator. Does not decide allocations or run seasons."""
from dataclasses import dataclass
from math import fsum
from .daily import (Soil, State, number, source_day, delivery, wheat_step,
                    rice_step, close_balance)


@dataclass(frozen=True)
class Zone:
    crop: str
    area_ha: float
    soil: Soil
    state: State
    etc_mm: float
    rain_mm: float
    conveyance_efficiency: float
    application_factor: float  # rice MUST be 1
    root_depth_m: float
    p_adjusted: float | None = None
    subsoil_theta: float | None = None
    seepage_reference_mm: float = 6.0


def evaluate_day(inflow_m3, zones, allocations_m3, *, rice_fill_m3=None):
    """Pure one-day evaluation with caller-supplied allocations.

    Rice day-1 fill is a separate guaranteed commitment included in the same
    source ledger, added to field inlet exactly once. Preparation must already
    have been paid on its own dated source day, via rice_opening/source_day.
    This function has no calendar or event scheduler: it cannot establish that
    an opening event was not repeated on a later date. A future season runner
    must enforce exactly-once event dates before it is authorized to run.
    """
    if not zones or set(zones) != set(allocations_m3):
        raise ValueError('allocations must cover exactly all zones, including zeros')
    if len({z.crop for z in zones.values()}) != 1:
        raise ValueError('separate wheat and rice cases, no shared cross-crop source')
    rice_fill_m3 = {} if rice_fill_m3 is None else rice_fill_m3
    if not set(rice_fill_m3).issubset(zones):
        raise ValueError('unknown fill zone')
    ledger = source_day(inflow_m3, allocations_m3, fixed_commitments=rice_fill_m3)
    outputs = {}
    rain_total = transfer_total = initial_total = final_total = out_total = 0.0
    for name, zone in zones.items():
        if zone.crop not in ('rice', 'wheat'):
            raise ValueError('unknown crop')
        if zone.crop == 'rice' and zone.application_factor != 1.0:
            raise ValueError('rice explicit balance forbids lumped application loss')
        if zone.crop == 'rice' and zone.root_depth_m != .5:
            raise ValueError('rice fixed root depth required')
        if zone.crop == 'wheat' and name in rice_fill_m3:
            raise ValueError('pond fill is rice-only')
        d = delivery(allocations_m3[name]+rice_fill_m3.get(name, 0.0),
            area_ha=zone.area_ha, conveyance_efficiency=zone.conveyance_efficiency,
            application_factor=zone.application_factor)
        common = dict(irrigation_mm=d['irrigation_mm'], rain_mm=zone.rain_mm, etc_mm=zone.etc_mm)
        if zone.crop == 'rice':
            r = rice_step(zone.state, zone.soil, seepage_reference_mm=zone.seepage_reference_mm, **common)
        else:
            r = wheat_step(zone.state, zone.soil, root_depth_m=zone.root_depth_m,
                p_adjusted=zone.p_adjusted, subsoil_theta=zone.subsoil_theta, **common)
        factor = 10*zone.area_ha
        rain_total += zone.rain_mm*factor
        transfer_total += r.root_domain_transfer_mm*factor
        initial_total += (zone.state.soil_mm+zone.state.pond_mm)*factor
        final_total += (r.state.soil_mm+r.state.pond_mm)*factor
        out_total += (r.eta_mm+r.seepage_mm+r.spill_mm+r.drainage_mm)*factor + d['conveyance_loss_m3']+d['application_loss_m3']
        outputs[name] = dict(delivery=d, fluxes=r)
    # Control volume includes source on this day, conveyance, root zone/pond.
    # Root transfer is a named domain expansion. Preparation is NOT included.
    incoming = inflow_m3+rain_total+transfer_total+initial_total
    outgoing = ledger['unused_m3']+out_total+final_total
    residual = incoming-outgoing
    close_balance(residual, incoming)
    return dict(source=ledger, zones=outputs, crop_period_residual_m3=residual,
                root_domain_transfer_m3=transfer_total, rain_m3=rain_total,
                initial_storage_m3=initial_total, final_storage_m3=final_total)
