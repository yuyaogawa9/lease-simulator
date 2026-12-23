from dataclasses import replace

import pytest

from lease_engine.presets import RETURN_CURVE, preset_inputs, vehicle_inputs
from lease_engine.return_rates import MAX_DEFAULT_RATE, typical_credit_score, with_model_rates
from lease_engine.vehicles import load_vehicles

TRUCK = "FORD F-150"


@pytest.mark.parametrize("vehicle, term", [(None, 24), (None, 39), (TRUCK, 36), ("FORD MACH E", 48)])
def test_return_rate_falls_as_the_car_is_worth_more(vehicle, term):
    inputs = preset_inputs(term) if vehicle is None else vehicle_inputs(vehicle, term)
    rates = [rate for _, rate in inputs.return_curve]
    assert rates == sorted(rates, reverse=True)
    assert 0 < inputs.default_rate < 0.5 and 0 < inputs.total_loss_rate < 0.5


def test_every_vehicle_has_customers():
    assert all(typical_credit_score(vehicle, term) for vehicle, term in load_vehicles().index)


def test_default_rate_is_capped_at_the_historical_high():
    assert vehicle_inputs("CHEVROLET EQUINOX - EV", 48).default_rate == MAX_DEFAULT_RATE
    assert vehicle_inputs(TRUCK, 36).default_rate < MAX_DEFAULT_RATE


def test_60_months_keeps_the_earlier_rates():
    assert typical_credit_score(None, 60) is None
    assert preset_inputs(60).return_curve == RETURN_CURVE


def test_defaults_rise_with_lower_scores_and_higher_prices():
    deal = vehicle_inputs(TRUCK, 36)
    score = typical_credit_score(TRUCK, 36)
    assert with_model_rates(deal, TRUCK, score, deal) == deal
    assert with_model_rates(deal, TRUCK, score - 60, deal).default_rate > deal.default_rate * 1.3
    dearer = replace(deal, selling_price=deal.selling_price * 1.1)
    assert with_model_rates(dearer, TRUCK, score, deal).default_rate > deal.default_rate
