import pytest

from lease_engine.presets import RETURN_CURVE, preset_inputs, vehicle_inputs
from lease_engine.return_rates import lease_end_rates


@pytest.mark.parametrize("term", [24, 36, 39, 48])
@pytest.mark.parametrize("group", ["ALL", "EV", "FORD", "GM", "NISSAN", "TOYOTA"])
def test_return_rate_falls_as_the_car_is_worth_more(group, term):
    severities, rates = zip(*lease_end_rates(group, term)["return_curve"])
    assert severities == (-0.3, -0.2, -0.1, 0.0, 0.1, 0.2, 0.3)
    assert list(rates) == sorted(rates, reverse=True)


def test_group_with_too_few_leases_uses_all_makers():
    assert lease_end_rates("TOYOTA", 24) == lease_end_rates("ALL", 24)


def test_60_months_keeps_the_earlier_table():
    assert lease_end_rates("ALL", 60) == {}
    assert preset_inputs(60).return_curve == RETURN_CURVE


def test_vehicle_uses_its_makers_rates():
    assert vehicle_inputs("FORD F-150", 36).return_curve == lease_end_rates("FORD", 36)["return_curve"]
    assert vehicle_inputs("FORD MACH E", 36).return_curve == lease_end_rates("EV", 36)["return_curve"]
