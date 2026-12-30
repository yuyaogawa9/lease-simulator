"""Lease deal inputs, validation, and customer payment math.

Rates and percentages are decimals (0.06 = 6%). Dollar amounts are per lease.
"""
from dataclasses import dataclass

UPFRONT = "upfront"
LEASE_END = "lease_end"

_POSITIVE_FIELDS = ("msrp", "selling_price", "term_months", "starting_market_value_pct")
_NON_NEGATIVE_FIELDS = (
    "acquisition_fee", "down_payment", "apr", "cash_rebate", "residual_subvention",
    "abs_rate", "required_return", "repo_cost", "insurance_deductible",
    "forecast_width", "vehicle_volatility", "default_volatility",
    "monthly_servicing_cost", "auction_cost", "disposition_fee",
)
_FRACTION_FIELDS = (
    "base_residual_pct", "oem_share_below_base", "advance_rate", "default_rate",
    "repo_haircut", "deficiency_recovery", "total_loss_rate", "gap_recovery",
    "first_day_depreciation",
)


@dataclass(frozen=True)
class LeaseInputs:
    # Deal
    msrp: float
    selling_price: float
    acquisition_fee: float
    down_payment: float
    term_months: int
    apr: float
    # Residual
    base_residual_pct: float
    starting_market_value_pct: float  # lease-end car of this term, at the latest used values
    # Incentives
    cash_rebate: float
    residual_subvention: float
    support_settlement: str
    oem_share_below_base: float
    # ABS funding
    abs_rate: float
    advance_rate: float
    required_return: float
    # Returns: (market value / contract residual - 1, return rate) points
    return_curve: tuple[tuple[float, float], ...]
    # Credit and insurance
    default_rate: float
    repo_haircut: float
    repo_cost: float
    deficiency_recovery: float
    total_loss_rate: float
    insurance_deductible: float
    gap_recovery: float
    first_day_depreciation: float
    # Uncertainty
    market_trend: float               # yearly change in used values
    forecast_width: float             # 1 = as simulated from history, 0 = no uncertainty
    vehicle_volatility: float
    default_volatility: float
    used_value_default_correlation: float
    # Costs
    monthly_servicing_cost: float
    auction_cost: float
    disposition_fee: float
    # Expected used value in months 0..term relative to month 0, before the trend; includes the
    # season. None means the season alone.
    value_path: tuple[float, ...] | None = None
    # Expected value of this car at ages 12..term, before the trend, relative to the starting
    # market value. None means a smooth fall from the selling price to the lease-end value.
    value_by_age: tuple[float, ...] | None = None
    # uvpm maker groups whose market index drives the simulated values, with weights that add to 1.
    # None means the saved market-wide simulation.
    market_groups: tuple[tuple[str, float], ...] | None = None

    def __post_init__(self) -> None:
        _validate_ranges(self)
        _validate_return_curve(self.return_curve)
        _validate_payment(self)

    @property
    def money_factor(self) -> float:
        return self.apr / 24

    @property
    def base_residual(self) -> float:
        return self.base_residual_pct * self.msrp

    @property
    def contract_residual(self) -> float:
        return self.base_residual + self.residual_subvention

    @property
    def trend_market_value(self) -> float:
        """Average market value at lease end if used values just follow the trend."""
        growth = (1 + self.market_trend) ** (self.term_months / 12)
        return self.starting_market_value_pct * growth * self.msrp

    @property
    def net_cap_cost(self) -> float:
        return self.lender_outlay + self.acquisition_fee

    @property
    def lender_outlay(self) -> float:
        """Cash the lender pays out; the acquisition fee is financed but kept by the lender."""
        return self.selling_price - self.down_payment - self.cash_rebate


def _validate_ranges(inputs: LeaseInputs) -> None:
    for name in _POSITIVE_FIELDS:
        _require(getattr(inputs, name) > 0, name, getattr(inputs, name), "must be above 0")
    for name in _NON_NEGATIVE_FIELDS:
        _require(getattr(inputs, name) >= 0, name, getattr(inputs, name), "cannot be negative")
    for name in _FRACTION_FIELDS:
        value = getattr(inputs, name)
        _require(0 <= value <= 1, name, value, "must be between 0 and 1")
    value = inputs.market_trend
    _require(value > -1, "market_trend", value, "must be above -100%")
    value = inputs.used_value_default_correlation
    _require(-1 <= value <= 1, "used_value_default_correlation", value, "must be between -1 and 1")
    value = inputs.support_settlement
    _require(value in (UPFRONT, LEASE_END), "support_settlement", value,
             f"must be '{UPFRONT}' or '{LEASE_END}'")


def _validate_return_curve(return_curve: tuple[tuple[float, float], ...]) -> None:
    severities = [severity for severity, _ in return_curve]
    rates = [rate for _, rate in return_curve]
    _require(len(return_curve) >= 2, "return_curve", return_curve, "needs at least two rows")
    is_increasing = all(low < high for low, high in zip(severities, severities[1:]))
    _require(is_increasing, "return_curve", severities, "severities must be in increasing order")
    are_probabilities = all(0 <= rate <= 1 for rate in rates)
    _require(are_probabilities, "return_curve", rates, "return rates must be between 0 and 1")


def _validate_payment(inputs: LeaseInputs) -> None:
    is_apr_usable = inputs.money_factor < 1 / inputs.term_months
    _require(is_apr_usable, "apr", inputs.apr, f"is too high for a {inputs.term_months}-month term")
    if inputs.net_cap_cost <= inputs.contract_residual:
        raise ValueError(
            f"No depreciation payment: net cap cost {inputs.net_cap_cost:,.0f} must exceed the "
            f"contract residual {inputs.contract_residual:,.0f}. Lower the down payment, rebate "
            "or residual."
        )


def _require(is_valid: bool, name: str, value: object, rule: str) -> None:
    if not is_valid:
        raise ValueError(f"{name} = {value}: {rule}")


def monthly_payment(inputs: LeaseInputs) -> float:
    """Standard lease payment: straight-line depreciation plus rent charge."""
    depreciation = (inputs.net_cap_cost - inputs.contract_residual) / inputs.term_months
    rent_charge = (inputs.net_cap_cost + inputs.contract_residual) * inputs.money_factor
    return depreciation + rent_charge


def equal_payment_subvention(cash_rebate: float, inputs: LeaseInputs) -> float:
    """Residual subvention that lowers the payment by the same amount as a cash rebate."""
    payment_cut_per_cash_dollar = 1 / inputs.term_months + inputs.money_factor
    payment_cut_per_residual_dollar = 1 / inputs.term_months - inputs.money_factor
    return cash_rebate * payment_cut_per_cash_dollar / payment_cut_per_residual_dollar
