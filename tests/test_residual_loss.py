from dataclasses import replace

import numpy as np
import pytest

from lease_engine import return_rates
from lease_engine.presets import vehicle_inputs
from lease_engine.profit import worst_5pct_average
from lease_engine.residual_loss import simulate_monthly, stress_table
from lease_engine.return_rates import HAZARD_SEVERITIES, monthly_chances, typical_credit_score
from lease_engine.scenarios import draw_scenarios

TRUCK = "FORD F-150"


@pytest.fixture(scope="module")
def deal():
    return vehicle_inputs(TRUCK, 36), TRUCK, typical_credit_score(TRUCK, 36), 0.0


@pytest.fixture(scope="module")
def result(deal):
    return simulate_monthly(deal[0], draw_scenarios(deal[0]), *deal[1:])


def test_every_lease_has_ended_by_maturity(deal):
    chances = monthly_chances(*deal)
    np.testing.assert_allclose(sum(chances.values())[-1], 1)
    assert all((chance >= 0).all() for chance in chances.values())


def test_chances_reproduce_rr_models_own_forecast(deal):
    """At rr_model's own severities, early endings match running it lease by lease."""
    inputs, vehicle, score, shift = deal
    customers, leases = return_rates._deal_leases(
        vehicle, 36, inputs.msrp, inputs.base_residual, inputs.contract_residual, shift, score)
    start = return_rates._model().last_month + 1
    leases = leases.reset_index(drop=True).assign(start_month=start, maturity=start + 36)
    forecast = return_rates._model().forecast(leases)
    forecast = forecast[forecast["to_maturity"].between(1, 35)]
    weight = (customers["leases"] / customers["leases"].sum()).to_numpy()[forecast["lease"]]

    severity = forecast.groupby("to_maturity")["severity"].mean()[::-1].to_numpy()
    still_open, ended = 1.0, {name: 0.0 for name in return_rates.OUTCOMES}
    for month, value in enumerate(severity):
        now = {name: still_open * np.interp(value, HAZARD_SEVERITIES, chance[month])
               for name, chance in monthly_chances(*deal).items()}
        ended = {name: ended[name] + now[name] for name in ended}
        still_open -= sum(now.values())
    for name in ["return", "payoff"]:
        assert ended[name] == pytest.approx((forecast[name] * weight).sum(), abs=0.015)


def test_shares_are_sensible(result):
    assert 0.9 < result.returned.sum() + result.bought.sum() < 1
    assert result.returned[:-1].sum() > 0.1  # some come back early
    assert worst_5pct_average(result.residual_result) < result.residual_result.mean()


def test_lower_paths_lose_more(deal, result):
    ends_low = draw_scenarios(deal[0]).used_value_z < -1
    assert result.residual_result[ends_low].mean() < result.residual_result[~ends_low].mean()


def test_stress_raises_returns_and_losses(deal):
    table = stress_table(*deal)
    assert table["returned"].is_monotonic_increasing
    assert table["result_per_lease"].is_monotonic_decreasing


def test_no_stress_is_the_forecast_without_uncertainty(deal):
    inputs, *rest = deal
    certain = replace(inputs, forecast_width=0.0)
    forecast = simulate_monthly(certain, draw_scenarios(certain), *rest).residual_result
    assert stress_table(*deal)["result_per_lease"][0] == pytest.approx(forecast.mean())
