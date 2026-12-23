import pytest

from lease_engine.presets import STARTING_MARKET_VALUE_PCT, preset_inputs, vehicle_inputs
from lease_engine.vehicles import load_vehicles, vehicle_names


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
                       "residual_subvention", "return_curve", "default_rate", "total_loss_rate"}
    typical = load_vehicles().loc[("FORD F-150", 36)]
    assert truck.contract_residual / truck.msrp == pytest.approx(typical["contract_residual_pct"])


def test_no_vehicles_at_60_months():
    assert vehicle_names(60) == []
