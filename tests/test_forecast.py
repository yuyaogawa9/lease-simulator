from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from lease_engine.forecast import (
    SCENARIO_COUNT, _month_number, load_history, market_paths, market_value_range, seasonal_factor,
    simulated_changes, uvpm_model,
)
from lease_engine.presets import preset_inputs, vehicle_inputs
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


def test_season_peaks_in_spring_bottoms_in_winter_and_repeats_yearly():
    months = np.arange(1, 13)
    season = seasonal_factor(months)
    calendar_month = pd.PeriodIndex(load_history().index[-1] + months).month
    assert calendar_month[season.argmax()] in (3, 4, 5)
    assert calendar_month[season.argmin()] in (11, 12)
    assert 1.03 < season.max() / season.min() < 1.10
    assert seasonal_factor(np.array([0, 36])).tolist() == pytest.approx([1, 1])
    np.testing.assert_allclose(seasonal_factor(months + 12), season)


def test_season_does_not_depend_on_the_width(example):
    certain = replace(example, forecast_width=0.0)
    months = np.arange(37)
    np.testing.assert_allclose(
        simulated_changes(certain, months, np.array([0.5]))[:, 0], seasonal_factor(months))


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


def test_paths_start_only_after_the_months_uvpm_has_seen():
    paths = market_paths(preset_inputs(36))
    assert paths.shape == (37, SCENARIO_COUNT)
    known_months = uvpm_model().last_month - _month_number(load_history().index[-1])
    assert (paths[:known_months + 1] == 0).all()
    assert paths[known_months + 1].std() > 0


def test_paths_can_fall_and_then_recover():
    paths = market_paths(vehicle_inputs("FORD F-150", 36))
    fell_then_recovered = (paths[14] < np.quantile(paths[14], 0.1)) & (paths[36] > np.median(paths[36]))
    assert fell_then_recovered.any()


def test_paths_are_centered_on_uvpms_forecast():
    for vehicle in ["FORD F-150", "TOYOTA CAMRY", "FORD MACH E"]:
        assert abs(np.median(market_paths(vehicle_inputs(vehicle, 36))[-1])) < 0.06


def test_makers_have_their_own_range_and_move_together():
    ford, nissan = (market_paths(vehicle_inputs(v, 36))[-1] for v in ["FORD F-150", "NISSAN ROGUE AWD"])
    assert ford.std() > 1.1 * nissan.std()
    assert np.corrcoef(ford, nissan)[0, 1] > 0.3


def test_electric_vehicles_have_the_widest_range():
    ev, ford = (market_paths(vehicle_inputs(v, 36))[-1] for v in ["FORD MACH E", "FORD F-150"])
    assert ev.std() > ford.std()


def test_profit_scenarios_follow_the_displayed_forecast_on_paths():
    inputs = replace(vehicle_inputs("FORD F-150", 36), market_trend=0.02)
    market_value = lease_end_market_value(inputs, draw_scenarios(inputs))
    displayed = market_value_range(inputs, PERCENTILES).iloc[-1]
    assert np.quantile(market_value, PERCENTILES) == pytest.approx(displayed.to_numpy())


def test_defaults_rise_when_paths_end_low():
    draws = draw_scenarios(preset_inputs(36))
    assert np.corrcoef(draws.used_value_z, draws.default_z)[0, 1] == pytest.approx(-0.30, abs=0.03)
    assert np.corrcoef(draws.market_paths[-1], draws.default_z)[0, 1] < -0.2


def test_60_months_keeps_the_saved_simulation():
    assert draw_scenarios(preset_inputs(60)).market_paths is None
