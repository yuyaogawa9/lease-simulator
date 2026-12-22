from dataclasses import replace

import numpy as np
import pandas as pd
import pytest
from scipy.special import ndtri

from lease_engine import forecast, profit
from lease_engine.compare import (
    break_even_apr, break_even_base_residual, break_even_used_value_change, compare_offers,
    describe_crossover, find_crossover, mix_curve, nearest_crossing, residual_advantage,
)
from lease_engine.deal import monthly_payment
from lease_engine.profit import simulate, worst_5pct_average
from lease_engine.scenarios import at_used_value_change, draw_scenarios


@pytest.fixture
def design_plan_model(monkeypatch):
    """The plan assumed 12% bell-curve volatility over 36 months, growing with the square root of time.

    It had no seasonal pattern and no cap on gains from returned cars.
    """
    percentiles = np.concatenate([np.logspace(-6, -3, 50), np.linspace(0.002, 0.998, 2_000),
                                  1 - np.logspace(-3, -6, 50)])
    volatility = 0.12 * np.sqrt(np.arange(61) / 36)[:, None]
    table = volatility * ndtri(percentiles) - volatility**2 / 2
    monkeypatch.setattr(forecast, "_load_forecast", lambda: (percentiles, table))
    monkeypatch.setattr(forecast, "_seasonal_pattern", lambda: pd.Series(0.0, index=range(1, 13)))
    monkeypatch.setattr(profit, "MAX_RETURN_GAIN", np.inf)


def test_reproduces_the_design_plan_table(example, design_plan_model):
    offers = compare_offers(example, 2_000.0)
    cash, residual = offers.cash_result, offers.residual_result

    assert cash.oem_cost.mean() == pytest.approx(2_000, abs=1)
    assert cash.lender_profit.mean() == pytest.approx(-252, abs=1)
    assert cash.combined_profit.mean() == pytest.approx(-2_252, abs=1)
    assert worst_5pct_average(cash.combined_profit) == pytest.approx(-4_811, abs=1)
    assert residual.oem_cost.mean() == pytest.approx(931, abs=1)
    assert residual.lender_profit.mean() == pytest.approx(-913, abs=1)
    assert residual.combined_profit.mean() == pytest.approx(-1_844, abs=1)
    assert worst_5pct_average(residual.combined_profit) == pytest.approx(-5_187, abs=1)
    assert offers.residual_win_rate == pytest.approx(0.722, abs=0.001)


def test_offers_replace_existing_incentives_and_match_payments(example):
    offers = compare_offers(replace(example, cash_rebate=500.0, residual_subvention=900.0), 2_000.0)
    assert offers.cash_inputs.residual_subvention == 0
    assert offers.residual_inputs.cash_rebate == 0
    assert monthly_payment(offers.cash_inputs) == pytest.approx(monthly_payment(offers.residual_inputs))


def test_mix_curve_ends_match_the_two_offers_at_one_payment(example):
    curve = mix_curve(example, 2_000.0)
    offers = compare_offers(example, 2_000.0)
    assert curve["cash_share"].iloc[[0, -1]].tolist() == [0.0, 1.0]
    assert curve["expected_combined"].iloc[0] == pytest.approx(offers.residual_result.combined_profit.mean())
    assert curve["expected_combined"].iloc[-1] == pytest.approx(offers.cash_result.combined_profit.mean())
    np.testing.assert_allclose(curve["payment"], curve["payment"].iloc[0])


def test_offers_are_equally_good_at_the_crossover(example):
    crossover = find_crossover(example, 2_000.0)
    assert -0.12 < crossover < -0.04
    assert residual_advantage(example, 2_000.0, crossover) == pytest.approx(0, abs=0.01)
    assert residual_advantage(example, 2_000.0, crossover - 0.03) < 0
    assert residual_advantage(example, 2_000.0, crossover + 0.03) > 0


def test_crossover_message_says_when_the_winner_flips(example):
    message = describe_crossover(example, 2_000.0)
    assert message.startswith("If used values follow the trend, residual support is cheaper.")
    assert "below" in message


def test_message_reports_no_crossover_instead_of_a_number(example):
    nobody_returns = replace(example, return_curve=((-0.1, 0.0), (0.1, 0.0)))
    assert find_crossover(nobody_returns, 2_000.0) is None
    assert "No crossover" in describe_crossover(nobody_returns, 2_000.0)


def test_zero_incentive_has_no_winner(example):
    assert describe_crossover(example, 0.0) == "Both offers are identical: there is no incentive to compare."


def test_break_even_apr_gives_zero_expected_profit(example):
    apr = break_even_apr(example)
    solved = replace(example, apr=apr)
    assert simulate(solved, draw_scenarios(solved)).lender_profit.mean() == pytest.approx(0, abs=0.1)
    assert apr > example.apr  # the example loses money at 6%


def test_break_even_base_residual_gives_zero_expected_profit(example):
    base_residual_pct = break_even_base_residual(example)
    solved = replace(example, base_residual_pct=base_residual_pct)
    assert simulate(solved, draw_scenarios(solved)).lender_profit.mean() == pytest.approx(0, abs=0.1)


def test_break_even_used_value_change_gives_zero_profit(example):
    change = break_even_used_value_change(example)
    assert simulate(*at_used_value_change(example, change)).lender_profit[0] == pytest.approx(0, abs=0.1)


def test_break_even_is_none_when_no_apr_in_range_works(example):
    assert break_even_apr(replace(example, monthly_servicing_cost=2_000.0)) is None


def test_nearest_crossing_picks_the_root_closest_to_the_current_value():
    def two_roots(x):
        return (x - 1) * (x - 5)
    assert nearest_crossing(two_roots, np.linspace(0, 6, 13), current=4.4) == pytest.approx(5)
    assert nearest_crossing(two_roots, np.linspace(0, 6, 13), current=0.0) == pytest.approx(1)
