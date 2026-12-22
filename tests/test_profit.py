from dataclasses import replace

import numpy as np
import pytest

from lease_engine.deal import monthly_payment
from lease_engine.profit import (
    MAX_RETURN_GAIN, abs_balloon_cushion, abs_coverage, severity_profile, simulate, used_value_curve,
    worst_5pct_average,
)
from lease_engine.scenarios import at_used_value_change, draw_scenarios
from lease_engine.schedule import implied_monthly_yield


def run(inputs):
    return simulate(inputs, draw_scenarios(inputs))


@pytest.fixture
def riskless(example):
    """Every lessee pays in full and buys the car; no fees, costs or uncertainty."""
    return replace(
        example, acquisition_fee=0.0, default_rate=0.0, total_loss_rate=0.0,
        forecast_width=0.0, vehicle_volatility=0.0, default_volatility=0.0,
        monthly_servicing_cost=0.0, auction_cost=0.0, required_return=example.abs_rate,
        return_curve=((-0.1, 0.0), (0.1, 0.0)),
    )


def test_zero_profit_when_abs_rate_equals_lease_yield(riskless):
    lease_yield = implied_monthly_yield(riskless) * 12
    result = run(replace(riskless, abs_rate=lease_yield, required_return=lease_yield))
    assert result.lender_profit.mean() == pytest.approx(0, abs=1e-6)


def test_cheaper_funding_makes_the_riskless_lease_profitable(riskless):
    assert run(riskless).lender_profit.mean() > 0


def test_drivers_add_up_to_net_profit_from_cash_flows(example):
    for settlement in ("lease_end", "upfront"):
        inputs = replace(example, residual_subvention=2_000.0, support_settlement=settlement,
                         oem_share_below_base=0.25, insurance_deductible=500.0, disposition_fee=395.0)
        result = run(inputs)
        np.testing.assert_allclose(sum(result.drivers.values()), result.net_profit, atol=1e-6)


def test_support_timing_only_moves_cost_when_there_is_no_capital_charge(example):
    inputs = replace(example, residual_subvention=2_000.0, required_return=example.abs_rate)
    at_end = run(inputs)
    upfront = run(replace(inputs, support_settlement="upfront"))
    np.testing.assert_allclose(at_end.combined_profit, upfront.combined_profit, atol=1e-6)
    assert at_end.oem_cost.mean() != pytest.approx(upfront.oem_cost.mean())


def test_lender_keeps_no_upside_when_the_car_is_bought(riskless):
    at_par = simulate(*at_used_value_change(riskless, 0.0))
    market_boom = simulate(*at_used_value_change(riskless, 0.5))
    assert market_boom.lender_profit[0] == pytest.approx(at_par.lender_profit[0])


def test_lower_used_values_never_help_the_lender(example):
    changes = np.linspace(-0.4, 0.4, 17)
    profits = [simulate(*at_used_value_change(example, change)).lender_profit[0] for change in changes]
    assert np.all(np.diff(profits) >= 0)


def test_lease_end_support_never_exceeds_subvention_without_loss_share(example):
    inputs = replace(example, residual_subvention=2_000.0)
    crash = simulate(*at_used_value_change(inputs, -0.6))
    assert 0 < crash.oem_cost[0] <= 2_000.0


def test_oem_loss_share_moves_cost_from_lender_to_oem(example):
    inputs = replace(example, required_return=example.abs_rate)
    unshared = run(inputs)
    shared = run(replace(inputs, oem_share_below_base=0.5))
    assert shared.lender_profit.mean() > unshared.lender_profit.mean()
    np.testing.assert_allclose(shared.combined_profit, unshared.combined_profit, atol=1e-6)


@pytest.mark.parametrize("change", [
    {"default_rate": 0.10}, {"monthly_servicing_cost": 30.0},
    {"auction_cost": 1_500.0}, {"required_return": 0.20}, {"abs_rate": 0.06},
    {"gap_recovery": 0.0}, {"repo_cost": 2_000.0},
])
def test_worse_assumptions_reduce_lender_profit(example, change):
    assert run(replace(example, **change)).lender_profit.mean() < run(example).lender_profit.mean()


def test_total_losses_cost_the_lender_when_there_is_no_residual_risk(riskless):
    # On a lease with expected residual losses, an insured total loss can help the lender instead.
    with_losses = run(replace(riskless, total_loss_rate=0.20))
    assert with_losses.lender_profit.mean() < run(riskless).lender_profit.mean()


def test_worst_5pct_average_uses_the_lowest_results():
    assert worst_5pct_average(np.arange(100.0)) == pytest.approx(2.0)


def test_abs_coverage_is_constant_until_maturity(example):
    table = abs_coverage(example)
    assert len(table) == example.term_months
    np.testing.assert_allclose(table["coverage"].iloc[:-1], 1 / example.advance_rate)
    assert table["lease_cash_due"].iloc[0] == pytest.approx(monthly_payment(example))
    assert table["lease_cash_due"].iloc[-1] == pytest.approx(example.contract_residual)
    assert table["abs_balance"].iloc[-1] == 0


def test_abs_principal_repays_the_whole_advance(example):
    table = abs_coverage(example)
    first_month_interest = table["abs_interest"].iloc[0]
    assert table["abs_principal"].sum() == pytest.approx(first_month_interest * 12 / example.abs_rate)


def test_severity_profile_accounts_for_every_lease(example):
    profile = severity_profile(example, draw_scenarios(example))
    assert profile["share_of_leases"].sum() == pytest.approx(1.0)
    assert (profile["return_rate"].diff().dropna() <= 1e-9).all()


def test_cars_returned_above_the_residual_earn_a_capped_gain(example):
    profile = severity_profile(example, draw_scenarios(example)).set_index("severity")
    per_car = profile["result_per_returned_car"]
    assert (per_car[["Below -30%", "-30 to -20%", "-20 to -10%", "-10 to 0%"]] < 0).all()
    assert (per_car[["0 to 10%", "10 to 20%", "20 to 30%", "Above 30%"]] > 0).all()
    assert per_car.max() == pytest.approx(MAX_RETURN_GAIN * example.contract_residual)


def test_severity_profile_adds_up_to_the_residual_result_in_profit(example):
    inputs = replace(example, default_rate=0.0, total_loss_rate=0.0)
    scenarios = draw_scenarios(inputs)
    discount = (1 + inputs.abs_rate / 12) ** -inputs.term_months
    in_profit = simulate(inputs, scenarios).drivers["Residual result"].mean()
    in_table = severity_profile(inputs, scenarios)["result_per_lease"].sum()
    assert in_table * discount == pytest.approx(in_profit)


def test_balloon_cushion_is_the_drop_that_leaves_market_value_equal_to_the_balloon(example):
    # Market value equals base residual here, so only the 85% advance rate matters.
    assert abs_balloon_cushion(example) == pytest.approx(0.15)


def test_used_value_curve_matches_single_simulations(example):
    curve = used_value_curve(example)
    row = curve.loc[np.isclose(curve["change"], -0.20)].iloc[0]
    single = simulate(*at_used_value_change(example, -0.20))
    assert row["lender_profit"] == pytest.approx(single.lender_profit[0])
    assert row["return_rate"] == pytest.approx(single.return_rate[0])
