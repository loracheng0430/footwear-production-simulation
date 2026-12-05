import unittest
from dataclasses import replace
from footwear_sim.model import Order, Policy, make_orders, simulate


def order(i, family="A", arrival=0, due=20):
    return Order(i, family, 10, arrival, due, (1., 1., 1.))


class SimulationTest(unittest.TestCase):
    def test_single_lot_matches_manual_calculation(self):
        result = simulate([order(0)], Policy("manual", helper_gain=0))
        self.assertAlmostEqual(result.completed[0], 18.1)
        self.assertEqual(result.throughput, 10)
        self.assertAlmostEqual(result.wip, 18.1 / 480)

    def test_changeover_added_only_when_family_changes(self):
        p = Policy("serial", wip_cap=1, helper_gain=0)
        same = simulate([order(0), order(1)], p)
        change = simulate([order(0), order(1, "B")], p)
        self.assertEqual(same.setup, 0)
        self.assertAlmostEqual(change.setup, 14)
        self.assertAlmostEqual(change.completed[1], 51.1)

    def test_wip_cap_and_backlog_in_service_metric(self):
        result = simulate([order(0), order(1)], Policy("cap", wip_cap=1, helper_gain=0))
        self.assertEqual(result.completed[0], result.released[1])
        self.assertEqual(result.on_time, .5)
        self.assertAlmostEqual(result.prerelease, 9.05)

    def test_horizon_boundary_and_drain(self):
        result = simulate([order(0, arrival=7)], Policy("manual", helper_gain=0), horizon=10)
        self.assertEqual(result.throughput, 0)
        self.assertAlmostEqual(result.wip, .3)
        self.assertAlmostEqual(result.completed[0], 25.1)
        self.assertAlmostEqual(result.utilization[0], .3)

    def test_simultaneous_completion_and_arrival(self):
        p = Policy("manual", wip_cap=1, helper_gain=0)
        first = simulate([order(0)], p).completed[0]
        result = simulate([order(0), order(1, arrival=first)], p)
        self.assertEqual(result.released[1], first)
        self.assertEqual(result.prerelease, 0.)

    def test_seed_pairs_demand_and_random_times_across_mix(self):
        a = make_orders("A-heavy", 9)
        b = make_orders("B-heavy", 9)
        self.assertEqual([replace(o, family="A") for o in a], [replace(o, family="A") for o in b])
        self.assertNotEqual([o.family for o in a], [o.family for o in b])

    def test_reporting_delay_without_adaptive_rule_has_no_effect(self):
        orders = make_orders("balanced", 81)
        p = Policy("constant")
        a, b = simulate(orders, p), simulate(orders, replace(p, delay=45))
        self.assertEqual(a.completed, b.completed)

    def test_helper_cannot_work_on_two_stations_at_once(self):
        orders = make_orders("balanced", 81, lots=60)
        result = simulate(orders, Policy("adaptive", adaptive=True))
        self.assertLessEqual(sum(result.hours_helped), 8 + 1e-12)
        self.assertGreater(result.hours_helped[0], 0)
        self.assertGreater(result.hours_helped[1], 0)
        self.assertEqual(result.hours_helped[2], 0)

    def test_invalid_configuration_rejected(self):
        with self.assertRaises(ValueError):
            simulate([order(0), order(0)], Policy("duplicate"))
        with self.assertRaises(ValueError):
            simulate([order(0)], Policy("bad-delay", delay=5))
