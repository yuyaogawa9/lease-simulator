from dataclasses import replace

import pytest

from lease_engine.forecast import load_history, market_value_range
from lease_engine.presets import STARTING_MARKET_VALUE_PCT, preset_inputs, vehicle_inputs
from lease_engine.vehicles import load_vehicles, value_by_month, vehicle_names


def test_every_vehicle_makes_a_valid_deal():
    for vehicle, term in load_vehicles().index:
        assert vehicle_inputs(vehicle, term).term_months == term


@pytest.mark.parametrize("term", [24, 36, 39, 48])
def test_average_market_value_is_close_to_the_auction_estimate(term):
    vehicles = load_vehicles().xs(term, level="term")
    average = (vehicles["market_value_pct"] * vehicles["leases"]).sum() / vehicles["leases"].sum()
    assert average == pytest.approx(STARTING_MARKET_VALUE_PCT[term], abs=0.05)


def test_vehicle_changes_only_its_own_starting_values():
    average, truck = preset_inputs(36), vehicle_inputs("FORD F-150", 36)
    changed = {name for name in vars(average) if getattr(average, name) != getattr(truck, name)}
    assert changed == {"msrp", "selling_price", "base_residual_pct", "starting_market_value_pct",
                       "residual_subvention", "return_curve", "default_rate", "total_loss_rate",
                       "value_path"}
    typical = load_vehicles().loc[("FORD F-150", 36)]
    assert truck.contract_residual / truck.msrp == pytest.approx(typical["contract_residual_pct"])


def test_no_vehicles_at_60_months():
    assert vehicle_names(60) == []


def test_forecast_follows_the_vehicles_path_from_todays_value():
    truck = vehicle_inputs("FORD F-150", 36)
    certain = market_value_range(replace(truck, forecast_width=0.0), [0.5])[0.5] / truck.msrp
    path = value_by_month("FORD F-150", 36)[certain.index]
    assert certain.tolist() == pytest.approx((path * truck.starting_market_value_pct).tolist())
    assert path.iloc[0] == 1


def test_makers_have_different_history_and_forecast():
    start = load_history().index[-1]
    toyota, nissan = value_by_month("TOYOTA CAMRY", 36), value_by_month("NISSAN ROGUE AWD", 36)
    assert toyota.iloc[-1] > 1.02 and nissan.iloc[-1] < 0.98
    assert toyota[:start].max() > nissan[:start].max() + 0.1
    assert nissan.min() > 0.7  # Nissan's wrong prices before October 2018 are left out
