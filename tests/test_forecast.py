from dataclasses import replace

import numpy as np
import pytest

from lease_engine.forecast import load_history, market_value_range, simulated_changes
from lease_engine.profit import lease_end_market_value
from lease_engine.scenarios import draw_scenarios

PERCENTILES = [0.05, 0.50, 0.95]


def test_forecast_starts_at_todays_value_right_after_the_history(example):
    forecast = market_value_range(example, PERCENTILES)
    assert forecast.index[0] == load_history().index[-1]
    assert forecast.iloc[0].tolist() == pytest.approx([example.starting_market_value_pct * example.msrp] * 3)
    assert len(forecast) == example.term_months + 1


def test_starting_level_is_the_latest_three_months():
    assert np.log(load_history().tail(3)).mean() == pytest.approx(0, abs=1e-3)


def test_trend_compounds_yearly(example):
    certain = replace(example, market_trend=-0.04, forecast_width=0.0)
    expected = example.starting_market_value_pct * example.msrp * 0.96**3
    assert market_value_range(certain, PERCENTILES).iloc[-1].tolist() == pytest.approx([expected] * 3)
    assert certain.trend_market_value == pytest.approx(expected)


def test_width_scales_the_range(example):
    month, percentiles = np.array([36]), np.array(PERCENTILES)
    normal = np.log(simulated_changes(example, month, percentiles))
    wide = np.log(simulated_changes(replace(example, forecast_width=2.0), month, percentiles))
    np.testing.assert_allclose(wide, 2 * normal)


def test_uncertainty_grows_with_time(example):
    forecast = market_value_range(example, PERCENTILES)
    spread = forecast[0.95] - forecast[0.05]
    assert spread.iloc[12] < spread.iloc[24] < spread.iloc[36]


def test_profit_scenarios_follow_the_displayed_forecast(example):
    inputs = replace(example, market_trend=0.02)
    market_value = lease_end_market_value(inputs, draw_scenarios(inputs))
    displayed = market_value_range(inputs, PERCENTILES).iloc[-1]
    assert np.quantile(market_value, PERCENTILES) == pytest.approx(displayed.to_numpy(), rel=0.02)
