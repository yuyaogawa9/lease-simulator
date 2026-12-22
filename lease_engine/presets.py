"""Starting assumptions by lease term, and where each one comes from."""
from dataclasses import dataclass

from lease_engine.deal import LEASE_END, LeaseInputs

# From scripts/build_residuals.py, using the master dataset of 2026-10-11.
CONTRACT_RESIDUAL_PCT = {24: 0.700, 36: 0.616, 39: 0.610, 48: 0.520, 60: 0.374}
BASE_RESIDUAL_PCT = {24: 0.595, 36: 0.537, 39: 0.517, 48: 0.440, 60: 0.374}
# From scripts/build_market_value.py, using the master dataset of 2026-10-11.
EXPECTED_MARKET_VALUE_PCT = {24: 0.643, 36: 0.595, 39: 0.582, 48: 0.530, 60: 0.449}
MSRP = 40_150.0

# From scripts/build_return_curve.py, using the master dataset of 2026-10-11.
RETURN_CURVE = (
    (-0.30, 0.974), (-0.20, 0.895), (-0.10, 0.684), (0.0, 0.367),
    (0.10, 0.157), (0.20, 0.078), (0.30, 0.063),
)


@dataclass(frozen=True)
class Source:
    is_placeholder: bool
    note: str


def _data(note: str) -> Source:
    return Source(False, note)


def _placeholder(note: str) -> Source:
    return Source(True, f"Placeholder, not from your data. {note}")


SOURCES = {
    "msrp": _data("Median MSRP in the lease ABS dataset."),
    "selling_price": _placeholder("Negotiated price before fees and incentives."),
    "acquisition_fee": _placeholder("Financed in the lease and kept by the lender."),
    "down_payment": _placeholder("Customer cash that reduces the cap cost."),
    "term_months": _data("One of the common terms in the dataset."),
    "apr": _placeholder("Money factor = APR / 2400, with APR in percent."),
    "base_residual_pct": _data(
        "Median for Nissan, GM, Ford and Toyota leases of this term written in 2025-26. ABS debt "
        "is sized on this value. The 60-month value rests on only 30 leases."),
    "expected_market_value_pct": _data(
        "Average auction value of Nissan, GM, Ford and Toyota leases that ended in the year to "
        "August 2026. It assumes used values stay at that level. The 60-month value rests on "
        "only 360 sales."),
    "cash_rebate": _placeholder("Paid by the OEM at signing; reduces the cap cost."),
    "residual_subvention": _data(
        "Contract residual above base residual. The starting value is the gap between the two "
        "medians for leases of this term written in 2025-26."),
    "support_settlement": _placeholder(
        "Lease end: the OEM covers actual shortfalls on returned cars, up to the subvention. "
        "Upfront: the OEM pays its present value at signing and the lender keeps the risk."),
    "oem_share_below_base": _placeholder(
        "Share of losses below the base residual that the OEM reimburses on returned cars."),
    "abs_rate": _placeholder("All-in cost of ABS debt, including issuance costs."),
    "advance_rate": _placeholder("ABS debt as a share of securitized value."),
    "required_return": _placeholder("Annual return required on the part ABS does not fund."),
    "return_curve": _data(
        "From 865,000 Nissan, GM, Ford and Toyota leases that ended near maturity in 2023-2026. "
        "Return rates differ by maker and were higher before 2021; see DECISIONS.md."),
    "default_rate": _data(
        "Lifetime rate: repossessions among leases with a known outcome. Probably low, "
        "because some repossessions are uncoded."),
    "repo_haircut": _placeholder("Discount to market value on a repossessed car."),
    "repo_cost": _placeholder("Repossession and transport cost per car."),
    "deficiency_recovery": _placeholder("Share of the unpaid balance collected after sale."),
    "total_loss_rate": _data(
        "Lifetime rate: 'other terminations' in the dataset. Probably high, because that "
        "group is not only insurance losses."),
    "insurance_deductible": _placeholder("Deducted from the insurance payout."),
    "gap_recovery": _placeholder("Share of balance above the payout that is recovered."),
    "first_day_depreciation": _placeholder("Drop from selling price once the car is used."),
    "market_volatility": _placeholder(
        "Uncertainty in used values that hits every car at once, over the full term."),
    "vehicle_volatility": _placeholder("Car-to-car variation around the market."),
    "default_volatility": _placeholder("Uncertainty in the program's default rate."),
    "used_value_default_correlation": _placeholder(
        "Negative means defaults tend to rise when used values fall."),
    "monthly_servicing_cost": _placeholder("Per active lease."),
    "auction_cost": _placeholder("Per returned car."),
    "disposition_fee": _placeholder("Collected from the lessee on each returned car."),
}


def preset_inputs(term_months: int) -> LeaseInputs:
    if term_months not in CONTRACT_RESIDUAL_PCT:
        raise ValueError(f"No preset for {term_months} months; use {list(CONTRACT_RESIDUAL_PCT)}")
    base_residual_pct = BASE_RESIDUAL_PCT[term_months]
    subvention_pct = CONTRACT_RESIDUAL_PCT[term_months] - base_residual_pct
    return LeaseInputs(
        msrp=MSRP, selling_price=38_000.0, acquisition_fee=695.0, down_payment=2_000.0,
        term_months=term_months, apr=0.06,
        base_residual_pct=base_residual_pct,
        expected_market_value_pct=EXPECTED_MARKET_VALUE_PCT[term_months],
        cash_rebate=0.0, residual_subvention=subvention_pct * MSRP,
        support_settlement=LEASE_END, oem_share_below_base=0.0,
        abs_rate=0.048, advance_rate=0.85, required_return=0.12,
        return_curve=RETURN_CURVE,
        default_rate=0.014, repo_haircut=0.10, repo_cost=500.0, deficiency_recovery=0.10,
        total_loss_rate=0.034, insurance_deductible=0.0, gap_recovery=0.90,
        first_day_depreciation=0.10,
        market_volatility=0.12, vehicle_volatility=0.10,
        default_volatility=0.35, used_value_default_correlation=-0.30,
        monthly_servicing_cost=12.0, auction_cost=400.0, disposition_fee=0.0,
    )
