import numpy as np
import pytest

from lease_engine.scenarios import at_used_value_change, draw_scenarios, return_rate


def test_same_seed_gives_identical_draws(example):
    first, second = draw_scenarios(example), draw_scenarios(example)
    np.testing.assert_array_equal(first.used_value_z, second.used_value_z)
    np.testing.assert_array_equal(first.default_z, second.default_z)


def test_draws_have_the_requested_correlation(example):
    draws = draw_scenarios(example)
    correlation = np.corrcoef(draws.used_value_z, draws.default_z)[0, 1]
    assert correlation == pytest.approx(-0.30, abs=0.03)


def test_return_rate_interpolates_between_table_rows(example):
    contract = 20_000.0
    market = np.array([19_000.0, 20_000.0, 21_000.0])  # -5%, 0%, +5%
    np.testing.assert_allclose(return_rate(market, contract, example.return_curve), [0.45, 0.35, 0.275])


def test_return_rate_is_flat_beyond_the_table(example):
    rates = return_rate(np.array([5_000.0, 60_000.0]), 20_000.0, example.return_curve)
    np.testing.assert_allclose(rates, [0.90, 0.08])


def test_fixed_used_value_change_removes_market_uncertainty(example):
    inputs, scenarios = at_used_value_change(example, -0.10)
    assert inputs.expected_market_value == pytest.approx(0.9 * example.expected_market_value)
    assert inputs.market_volatility == 0
    assert scenarios.used_value_z.tolist() == [0.0]
