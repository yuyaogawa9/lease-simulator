import pytest

from lease_engine.deal import LeaseInputs

EXAMPLE_RETURN_CURVE = (
    (-0.30, 0.90), (-0.20, 0.75), (-0.10, 0.55), (0.0, 0.35),
    (0.10, 0.20), (0.20, 0.12), (0.30, 0.08),
)


@pytest.fixture
def example() -> LeaseInputs:
    """The illustrative 36-month deal from the design plan, with no incentives."""
    return LeaseInputs(
        msrp=40_150.0, selling_price=38_000.0, acquisition_fee=695.0, down_payment=2_000.0,
        term_months=36, apr=0.06,
        base_residual_pct=0.488, starting_market_value_pct=0.488,
        cash_rebate=0.0, residual_subvention=0.0,
        support_settlement="lease_end", oem_share_below_base=0.0,
        abs_rate=0.048, advance_rate=0.85, required_return=0.12,
        return_curve=EXAMPLE_RETURN_CURVE,
        default_rate=0.014, repo_haircut=0.10, repo_cost=500.0, deficiency_recovery=0.10,
        total_loss_rate=0.034, insurance_deductible=0.0, gap_recovery=0.90,
        first_day_depreciation=0.10,
        market_trend=0.0, forecast_width=1.0, vehicle_volatility=0.10,
        default_volatility=0.35, used_value_default_correlation=-0.30,
        monthly_servicing_cost=12.0, auction_cost=400.0, disposition_fee=0.0,
    )
