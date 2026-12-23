import unittest
from datetime import date, timedelta

from auraquant import dated
from auraquant.dated import Contract, Market

FIRST, DAY = date(2021, 3, 1), timedelta(days=1)


def market(spot, future, days=31, highs=None, volume=2e6):
    """Contract delivered on day `days`; `spot` and `future` map a day index to a price."""
    contract = Contract(FIRST + days * DAY)
    result = Market([contract], {}, {}, {})
    for n in range(-1, days + 5):
        day = FIRST + n * DAY
        result.spot_open[day] = result.spot_close[day] = result.spot_delivery[day] = spot(n)
        if n <= days:
            contract.open[day] = contract.close[day] = contract.mark_open[day] = contract.mark_high[day] = future(n)
            contract.volume[day] = volume
    for n, price in (highs or {}).items():
        contract.mark_high[FIRST + n * DAY] = price
    return result


RATES = {FIRST + n * DAY: 0.0 for n in range(-10, 60)}


def run(m, days=33):
    return dated.replay({'X': m}, RATES, FIRST, FIRST + days * DAY)


class DatedTests(unittest.TestCase):
    def test_gain_is_the_premium_whatever_the_price_does(self):
        expected = dated.COIN * (0.05 - dated.SPOT_COST - 1.05 * dated.FUTURE_COST)
        for drift in (-0.01, 0.0, 0.003):
            end = 100 * (1 + drift * 31)
            out = run(market(lambda n: 100 * (1 + drift * n), lambda n: 105 * (1 + drift * n)))
            cost = dated.COIN * end / 100 * (dated.SPOT_COST + dated.DELIVERY_COST)
            self.assertEqual([e[2] for e in out['events']], ['enter', 'deliver'])
            self.assertAlmostEqual(out['curve'][-1][1], 1 + expected - cost, places=9)

    def test_stays_out_when_premium_or_volume_is_small(self):
        flat = lambda n: 100.0
        self.assertEqual(run(market(flat, lambda n: 100.5))['events'], [])
        self.assertEqual(run(market(flat, lambda n: 105.0, volume=1e5))['events'], [])

    def test_choice_does_not_use_the_entry_day_close(self):
        m = market(lambda n: 100.0, lambda n: 100.0)
        m.contracts[0].close[FIRST] = 120.0
        self.assertIsNone(dated.choose(m, FIRST, 0.03))
        self.assertIsNotNone(dated.choose(m, FIRST + DAY, 0.03))

    def test_idle_money_earns_the_cash_rate(self):
        rates = {day: 0.0365 for day in RATES}
        out = dated.replay({'X': market(lambda n: 100.0, lambda n: 100.0)}, rates, FIRST, FIRST + 10 * DAY)
        self.assertAlmostEqual(out['curve'][-1][1], 1.0001 ** 10)

    def test_cut_back_restores_margin_and_costs_only_fees(self):
        out = run(market(lambda n: 100.0 if n < 5 else 125.0, lambda n: 105.0 if n < 5 else 131.25))
        self.assertEqual([e[2] for e in out['events']], ['enter', 'cut back', 'deliver'])
        self.assertGreater(out['curve'][-1][1], 1.02)

    def test_spike_in_the_mark_price_liquidates(self):
        out = run(market(lambda n: 100.0, lambda n: 105.0, highs={5: 160.0}), days=7)
        self.assertEqual([e[2] for e in out['events']][:2], ['enter', 'liquidated'])
        self.assertLess(out['curve'][-1][1], 0.70)

    def test_one_good_year_is_not_enough(self):
        rates = {date(2020, 12, 20) + n * DAY: 0.0 for n in range(1200)}
        curve = [(date(2021, 1, 1), 1.0), (date(2022, 1, 1), 1.4), (date(2023, 1, 1), 1.4), (date(2024, 1, 1), 1.4)]
        out = dated.evaluate({'curve': curve, 'events': [], 'held': 0}, rates)
        self.assertTrue(out['tests']['mean_excess_3pp'])
        self.assertFalse(out['passed'])


if __name__ == '__main__':
    unittest.main()
