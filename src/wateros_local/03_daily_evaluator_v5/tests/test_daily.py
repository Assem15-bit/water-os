"""Bounded accounting fixtures, not policy/season performance experiments."""
import unittest
import random
import math
from evaluator.daily import (Soil, State, rice_step, wheat_step, delivery,
    source_day, rice_opening, seasonal_index, service, window_metrics, fairness)


class AccountingTests(unittest.TestCase):
    def setUp(self):
        self.soil = Soil(.15, .32, .46)
        self.sat = self.soil.capacity(.5, .46)
        self.fc = self.soil.capacity(.5, .32)

    def rice(self, state=None, **kw):
        opts = dict(irrigation_mm=0, rain_mm=0, etc_mm=0, seepage_reference_mm=6)
        opts.update(kw)
        return rice_step(state or State(self.sat, 0, .5), self.soil, **opts)

    def wheat(self, state=None, **kw):
        opts = dict(root_depth_m=.3, irrigation_mm=0, rain_mm=0, etc_mm=0, p_adjusted=.55)
        opts.update(kw)
        return wheat_step(state or State(51, 0, .3), self.soil, **opts)

    def assert_fluxes(self, r, before, crop, etc):
        self.assertLessEqual(abs(r.balance_residual_mm), 1e-8)
        self.assertGreaterEqual(r.state.soil_mm, -1e-10)
        cap = self.soil.capacity(r.state.root_depth_m, .46 if crop == 'rice' else .32)
        self.assertLessEqual(r.state.soil_mm, cap + 1e-9)
        self.assertGreaterEqual(r.state.pond_mm, -1e-10)
        self.assertLessEqual(r.state.pond_mm, 100 + 1e-9)
        self.assertGreaterEqual(r.eta_mm, 0)
        self.assertLessEqual(r.eta_mm, etc)
        lhs = before.soil_mm+before.pond_mm+r.irrigation_mm+r.rain_mm+r.root_domain_transfer_mm
        rhs = r.state.soil_mm+r.state.pond_mm+r.eta_mm+r.seepage_mm+r.spill_mm+r.drainage_mm
        self.assertAlmostEqual(lhs, rhs, places=8)
        if crop == 'rice' and r.state.pond_mm > 1e-9:
            self.assertAlmostEqual(r.state.soil_mm, self.sat)

    def test_rice_hand_identity(self):
        r = self.rice(irrigation_mm=100, etc_mm=5)
        self.assertAlmostEqual(r.state.soil_mm, 155)
        self.assertAlmostEqual(r.state.pond_mm, 89)
        self.assertEqual((r.eta_mm, r.seepage_mm, r.spill_mm), (5, 6, 0))

    def test_rice_rain_is_once_not_effective_plus_raw(self):
        r = self.rice(State(100, 0, .5), rain_mm=10, seepage_reference_mm=0)
        self.assertEqual(r.state.soil_mm, 110)

    def test_rice_no_pond_does_not_mean_no_et(self):
        r = self.rice(State(self.fc, 0, .5), etc_mm=5)
        self.assertGreater(r.eta_mm, 0)
        self.assertLess(r.et_factor, 1)
        self.assertEqual(r.seepage_mm, 0)

    def test_rice_exhaustion_capped(self):
        r = self.rice(State(1, 0, .5), etc_mm=10000)
        self.assertEqual(r.eta_mm, 1)
        self.assertEqual(r.state.soil_mm, 0)
        self.assertEqual(r.seepage_mm, 0)

    def test_rice_overflow_named_before_et(self):
        r = self.rice(irrigation_mm=120, etc_mm=5)
        self.assertAlmostEqual(r.spill_mm, 20)
        self.assertEqual(r.state.pond_mm, 89)

    def test_rice_seepage_bounded_above_fc(self):
        r = self.rice(State(self.fc+2, 0, .5))
        self.assertEqual(r.seepage_mm, 2)
        self.assertEqual(r.state.soil_mm, self.fc)

    def test_rice_invalid_pond_invariant(self):
        with self.assertRaises(ValueError):
            self.rice(State(self.fc, 1, .5))

    def test_rice_no_double_application_loss(self):
        d = delivery(1000, area_ha=1, conveyance_efficiency=.811)
        self.assertEqual(d['irrigation_mm'], 81.1)
        self.assertEqual(d['application_loss_m3'], 0)
        self.assertAlmostEqual(d['conveyance_loss_m3'], 189)

    def test_wheat_hand_identity(self):
        r = self.wheat(etc_mm=5)
        self.assertAlmostEqual(r.state.soil_mm, 46)
        self.assertEqual(r.eta_mm, 5)

    def test_wheat_raw_boundary(self):
        cap = self.soil.capacity(.3, .32)
        r = self.wheat(State(cap*(1-.55), 0, .3), etc_mm=2)
        self.assertAlmostEqual(r.et_factor, 1)

    def test_wheat_dry_and_drainage(self):
        r = self.wheat(State(0, 0, .3), etc_mm=8)
        self.assertEqual(r.eta_mm, 0)
        r = self.wheat(rain_mm=10, irrigation_mm=10, etc_mm=5)
        self.assertAlmostEqual(r.drainage_mm, 20)
        self.assertAlmostEqual(r.state.soil_mm, 46)

    def test_root_growth_requires_subsoil(self):
        with self.assertRaisesRegex(ValueError, 'explicit subsoil'):
            self.wheat(root_depth_m=.4)

    def test_root_growth_field_capacity_fixture_not_default(self):
        r = self.wheat(root_depth_m=.4, subsoil_theta=.32)
        self.assertAlmostEqual(r.root_domain_transfer_mm, 17)
        self.assertAlmostEqual(r.state.soil_mm, 68)
        self.assertAlmostEqual(r.balance_residual_mm, 0)

    def test_root_growth_wilting_fixture_no_created_water(self):
        r = self.wheat(root_depth_m=.4, subsoil_theta=.15)
        self.assertEqual(r.root_domain_transfer_mm, 0)
        self.assertEqual(r.state.soil_mm, 51)

    def test_root_shrinkage_rejected(self):
        with self.assertRaises(ValueError):
            self.wheat(root_depth_m=.2)

    def test_source_unused_not_carryover(self):
        self.assertEqual(source_day(100, {'a':30})['unused_m3'], 70)
        with self.assertRaises(ValueError):
            source_day(0, {'a':1})

    def test_source_fixed_inside_budget(self):
        r = source_day(100, {'a':20}, fixed_commitments={'fill':70})
        self.assertEqual(r['unused_m3'], 10)
        self.assertEqual(r['total_withdrawal_m3'], 90)
        with self.assertRaises(ValueError):
            source_day(100, {'a':40}, fixed_commitments={'fill':70})

    def test_source_overallocation_rejected_not_rescaled(self):
        with self.assertRaises(ValueError):
            source_day(1, {'a':.6, 'b':.6})

    def test_efficiency_flux_identity(self):
        r = delivery(1000, area_ha=2, conveyance_efficiency=.811, application_factor=.68035)
        self.assertAlmostEqual(r['root_input_m3']+r['conveyance_loss_m3']+r['application_loss_m3'], 1000)
        self.assertAlmostEqual(r['irrigation_mm'], 1000*.811*.68035/20)

    def test_rice_opening_paid_once_no_free_pond(self):
        prep, fill = 200*10/.811, 100*10/.811
        opening = rice_opening(self.soil, area_ha=1, conveyance_efficiency=.811,
            preparation_source_m3=prep, pond_fill_source_m3=fill)
        self.assertEqual(opening['state'].pond_mm, 0)
        self.assertAlmostEqual(opening['state'].soil_mm, 155)
        self.assertFalse(opening['preseason_balance_closed'])
        first = self.rice(opening['state'], irrigation_mm=opening['first_day_fill_mm'])
        self.assertAlmostEqual(first.state.pond_mm, 94)
        self.assertAlmostEqual(first.spill_mm, 0)
        with self.assertRaises(ValueError):
            rice_opening(self.soil, area_ha=1, conveyance_efficiency=.811,
                preparation_source_m3=0, pond_fill_source_m3=fill)

    def test_index_season_totals_not_daily_ratio(self):
        self.assertAlmostEqual(seasonal_index([1, 0], [1, 9], ky=1), .1)
        self.assertEqual(seasonal_index([0, 0], [1, 9], ky=1.35), 0)
        self.assertEqual(seasonal_index([1, 9], [1, 9], ky=1.35), 1)

    def test_index_timing_invariance_not_biological_claim(self):
        self.assertEqual(seasonal_index([0, 2], [2, 2], ky=1.35),
                         seasonal_index([2, 0], [2, 2], ky=1.35))

    def test_zero_denominators_explicit(self):
        self.assertIsNone(service([0], [0]))
        self.assertIsNone(seasonal_index([0], [0], ky=1.35))
        r = window_metrics({'z':[0]}, {'z':[0]}, {'z':1})
        self.assertIsNone(r['objective'])

    def test_weighted_slacks_identity(self):
        r = window_metrics({'a':[3], 'b':[0]}, {'a':[5], 'b':[5]}, {'a':3, 'b':1})
        self.assertAlmostEqual(r['A'], .25)
        self.assertAlmostEqual(r['B'], .55)
        self.assertAlmostEqual(r['objective'], 30.5)

    def test_gini_known_and_zero_convention(self):
        r = fairness({'a':0, 'b':1}, {'a':1, 'b':3})
        self.assertEqual(r['unweighted_zone_gini'], .5)
        self.assertEqual(r['area_weighted_relative_production'], .75)
        r = fairness({'a':0, 'b':0}, {'a':1, 'b':3})
        self.assertEqual(r['unweighted_zone_gini'], 0)
        self.assertTrue(r['all_zero'])
        self.assertEqual(r['area_weighted_relative_production'], 0)

    def test_invalid_values_rejected(self):
        for bad in [-1, math.nan, math.inf, True]:
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    source_day(100, {'a':bad})
                with self.assertRaises(ValueError):
                    self.rice(rain_mm=bad)
        with self.assertRaises(ValueError):
            seasonal_index([2], [1], ky=1)
        with self.assertRaises(ValueError):
            delivery(1, area_ha=1, conveyance_efficiency=0)
        with self.assertRaises(ValueError):
            Soil(.3, .2, .4)

    def test_deterministic_same_inputs_same_outputs(self):
        self.assertEqual(self.rice(etc_mm=7), self.rice(etc_mm=7))
        self.assertEqual(self.wheat(etc_mm=7), self.wheat(etc_mm=7))

    def test_randomized_single_day_conservation_rice_1000(self):
        rng = random.Random(412)
        for i in range(1000):
            h = rng.uniform(0,100) if i%2 else 0
            b = self.sat if h else rng.uniform(0,self.sat)
            state = State(b,h,.5)
            etc = rng.uniform(0,300)
            r = self.rice(state, irrigation_mm=rng.uniform(0,300), rain_mm=rng.uniform(0,200),
                          etc_mm=etc, seepage_reference_mm=rng.choice([4,6,8]))
            self.assert_fluxes(r, state, 'rice', etc)

    def test_randomized_single_day_conservation_wheat_1000(self):
        rng = random.Random(413)
        for i in range(1000):
            depth = rng.uniform(.3,1.4)
            state = State(rng.uniform(0,self.soil.capacity(depth,.32)),0,depth)
            new_depth = depth+rng.uniform(0,.1)
            etc = rng.uniform(0,300)
            r = self.wheat(state, root_depth_m=new_depth, subsoil_theta=rng.uniform(.15,.32),
                irrigation_mm=rng.uniform(0,100), rain_mm=rng.uniform(0,100),
                p_adjusted=rng.uniform(.1,.8), etc_mm=etc)
            self.assert_fluxes(r, state, 'wheat', etc)

    def test_seven_day_drydown_fixture_not_policy_run(self):
        state = State(self.sat,100,.5)
        before = state.soil_mm+state.pond_mm
        out = 0
        for _ in range(7):
            r = self.rice(state, etc_mm=8)
            state = r.state
            out += r.eta_mm+r.seepage_mm+r.spill_mm
        self.assertAlmostEqual(before, state.soil_mm+state.pond_mm+out)
        self.assertAlmostEqual(state.soil_mm, 155)
        self.assertAlmostEqual(state.pond_mm, 2)


if __name__ == '__main__':
    unittest.main()
