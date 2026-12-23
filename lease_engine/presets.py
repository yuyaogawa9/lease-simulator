"""Starting assumptions by lease term, and where each one comes from."""
from dataclasses import dataclass, replace

from lease_engine.deal import LEASE_END, LeaseInputs
from lease_engine.return_rates import lease_end_rates
from lease_engine.vehicles import load_vehicles

# From scripts/build_residuals.py, using the master dataset of 2026-10-11.
CONTRACT_RESIDUAL_PCT = {24: 0.700, 36: 0.616, 39: 0.610, 48: 0.520, 60: 0.374}
BASE_RESIDUAL_PCT = {24: 0.595, 36: 0.537, 39: 0.517, 48: 0.440, 60: 0.374}
# From scripts/build_forecast.py, using the master dataset of 2026-10-11.
STARTING_MARKET_VALUE_PCT = {24: 0.613, 36: 0.568, 39: 0.556, 48: 0.506, 60: 0.429}
VEHICLE_VOLATILITY = 0.099
MSRP = 40_150.0

# For 60-month leases, which rr_model does not cover. The return table is from
# scripts/build_return_curve.py, using the master dataset of 2026-10-11.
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
    "starting_market_value_pct": _data(
        "What an average car coming off a lease of this term is worth today: Nissan, GM, Ford "
        "and Toyota auction prices for June-August 2026. The forecast starts here. The 60-month "
        "value rests on only 360 sales."),
    "market_trend": _data(
        "Your view, not an estimate. The forecast is centered on this trend; 0% keeps it around "
        "today's level. Used values fell about 4% a year over the three years to August 2026."),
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
        "From rr_model, for a lease of this term written now and reaching maturity. It assumes "
        "customers' behavior gradually returns to its 2017-2026 average. At 60 months: actual "
        "rates for all makers in 2023-2026. See DECISIONS.md."),
    "default_rate": _data(
        "Lifetime rate of repossession for this term, before any early return or payoff, from "
        "rr_model. At 60 months: the share of all leases with a known outcome."),
    "repo_haircut": _placeholder("Discount to market value on a repossessed car."),
    "repo_cost": _placeholder("Repossession and transport cost per car."),
    "deficiency_recovery": _placeholder("Share of the unpaid balance collected after sale."),
    "total_loss_rate": _data(
        "Lifetime rate of 'other terminations' for this term, before any early return or payoff, "
        "from rr_model. That group is not only insurance losses. At 60 months: the share of all "
        "leases with a known outcome."),
    "insurance_deductible": _placeholder("Deducted from the insurance payout."),
    "gap_recovery": _placeholder("Share of balance above the payout that is recovered."),
    "first_day_depreciation": _placeholder("Drop from selling price once the car is used."),
    "forecast_width": _data(
        "100% uses the range simulated from 2017-2026 auction prices. Higher widens it, lower "
        "narrows it, 0% removes it. That history covers only about three separate 36-month "
        "periods; see DECISIONS.md."),
    "vehicle_volatility": _data(
        "Car-to-car variation around the market: the spread of 2023-2026 auction prices for the "
        "same model and age in the same month."),
    "default_volatility": _placeholder("Uncertainty in the program's default rate."),
    "used_value_default_correlation": _placeholder(
        "Negative means defaults tend to rise when used values fall."),
    "monthly_servicing_cost": _placeholder("Per active lease."),
    "auction_cost": _placeholder("Per returned car."),
    "disposition_fee": _placeholder("Collected from the lessee on each returned car."),
}

# Notes that differ once a vehicle is picked
VEHICLE_SOURCES = {
    "msrp": _data("Median MSRP for this model and term, on leases written in 2025-26."),
    "selling_price": _placeholder("Set at the same share of MSRP as the average vehicle."),
    "base_residual_pct": _data(
        "Median for this model and term, on leases written in 2025-26. ABS debt is sized on "
        "this value."),
    "starting_market_value_pct": _data(
        "What this model is worth today at the end of a lease of this term, from the uvpm model. "
        "The forecast starts here. It does not update if you edit the MSRP or residual."),
    "residual_subvention": _data(
        "Contract residual above base residual, from the medians for this model and term."),
    "return_curve": _data(
        "From rr_model, for this maker's leases of this term, written now and reaching maturity. "
        "It assumes customers' behavior gradually returns to its 2017-2026 average. Electric "
        "vehicles of all makers share one table. See DECISIONS.md."),
    "default_rate": _data(
        "Lifetime rate of repossession for this maker and term, before any early return or "
        "payoff, from rr_model."),
    "total_loss_rate": _data(
        "Lifetime rate of 'other terminations' for this maker and term, before any early return "
        "or payoff, from rr_model. That group is not only insurance losses."),
}


def preset_inputs(term_months: int) -> LeaseInputs:
    if term_months not in CONTRACT_RESIDUAL_PCT:
        raise ValueError(f"No preset for {term_months} months; use {list(CONTRACT_RESIDUAL_PCT)}")
    base_residual_pct = BASE_RESIDUAL_PCT[term_months]
    subvention_pct = CONTRACT_RESIDUAL_PCT[term_months] - base_residual_pct
    average = LeaseInputs(
        msrp=MSRP, selling_price=38_000.0, acquisition_fee=695.0, down_payment=2_000.0,
        term_months=term_months, apr=0.06,
        base_residual_pct=base_residual_pct,
        starting_market_value_pct=STARTING_MARKET_VALUE_PCT[term_months],
        cash_rebate=0.0, residual_subvention=subvention_pct * MSRP,
        support_settlement=LEASE_END, oem_share_below_base=0.0,
        abs_rate=0.048, advance_rate=0.85, required_return=0.12,
        return_curve=RETURN_CURVE,
        default_rate=0.014, repo_haircut=0.10, repo_cost=500.0, deficiency_recovery=0.10,
        total_loss_rate=0.034, insurance_deductible=0.0, gap_recovery=0.90,
        first_day_depreciation=0.10,
        market_trend=0.0, forecast_width=1.0, vehicle_volatility=VEHICLE_VOLATILITY,
        default_volatility=0.35, used_value_default_correlation=-0.30,
        monthly_servicing_cost=12.0, auction_cost=400.0, disposition_fee=0.0,
    )
    return replace(average, **lease_end_rates("ALL", term_months))


def vehicle_inputs(vehicle: str, term_months: int) -> LeaseInputs:
    """The starting deal for this term, with the vehicle's own values and its maker's rates."""
    average = preset_inputs(term_months)
    typical = load_vehicles().loc[(vehicle, term_months)]
    msrp = float(typical["msrp"])
    subvention_pct = max(typical["contract_residual_pct"] - typical["base_residual_pct"], 0.0)
    return replace(
        average, msrp=msrp,
        selling_price=round(average.selling_price / average.msrp * msrp),
        base_residual_pct=float(typical["base_residual_pct"]),
        starting_market_value_pct=float(typical["market_value_pct"]),
        residual_subvention=float(subvention_pct * msrp),
        **lease_end_rates(typical["group"], term_months),
    )
