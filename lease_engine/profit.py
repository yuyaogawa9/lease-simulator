"""Lease cash flows and profit for the lender, the OEM, and both combined.

All profit figures are present values per lease at signing, discounted at the ABS rate.
Per-scenario arrays have shape (scenarios,); monthly arrays have shape (months, scenarios).
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.special import ndtr, ndtri

from lease_engine.deal import UPFRONT, LeaseInputs, monthly_payment
from lease_engine.forecast import changes_on_paths, expected_changes, simulated_changes
from lease_engine.scenarios import (
    USED_VALUE_CHANGES, Scenarios, at_used_value_change, return_rate,
)
from lease_engine.schedule import Schedule, build_schedule, remaining_value

VEHICLE_POINTS = 101  # evenly weighted points for car-to-car variation
MAX_RETURN_GAIN = 0.30  # most a returned car can earn, as a share of contract residual
SEVERITY_BUCKETS = np.array([-np.inf, -0.3, -0.2, -0.1, 0.0, 0.1, 0.2, 0.3, np.inf])
SEVERITY_LABELS = [
    "Below -30%", "-30 to -20%", "-20 to -10%", "-10 to 0%",
    "0 to 10%", "10 to 20%", "20 to 30%", "Above 30%",
]


@dataclass(frozen=True)
class ProgramResult:
    net_profit: np.ndarray       # after ABS funding cost, before the capital charge
    capital_charge: np.ndarray   # required return on the part ABS does not fund
    oem_cost: np.ndarray
    return_rate: np.ndarray      # among leases that reach maturity
    drivers: dict[str, np.ndarray]

    @property
    def lender_profit(self) -> np.ndarray:
        return self.net_profit - self.capital_charge

    @property
    def combined_profit(self) -> np.ndarray:
        return self.lender_profit - self.oem_cost


@dataclass(frozen=True)
class _TermOutcome:
    """What happens in months 1..term, before the maturity settlement."""
    alive: np.ndarray            # share still active after month m, m = 0..term
    default_share: np.ndarray
    total_loss_share: np.ndarray
    default_cash: np.ndarray     # recovered per defaulted lease
    total_loss_cash: np.ndarray  # recovered per totaled lease


@dataclass(frozen=True)
class _MaturityOutcome:
    """Averages per lease reaching maturity."""
    return_rate: np.ndarray
    residual_result: np.ndarray  # gain or loss against contract residual on returned cars
    disposal_result: np.ndarray  # disposition fee less auction cost on returned cars
    oem_support: np.ndarray


def simulate(inputs: LeaseInputs, scenarios: Scenarios) -> ProgramResult:
    schedule = build_schedule(inputs)
    during_term = _term_outcome(inputs, scenarios, schedule)
    at_maturity = _maturity_outcome(inputs, scenarios)
    discount = _discount_factors(inputs)

    upfront_support = _upfront_support(inputs)
    lease_end_support = during_term.alive[-1] * at_maturity.oem_support * discount[-1]
    cash = _monthly_cash(inputs, during_term, at_maturity)
    net_profit = discount @ cash - inputs.lender_outlay + upfront_support

    return ProgramResult(
        net_profit=net_profit,
        capital_charge=_capital_charge(inputs, schedule, during_term.alive),
        oem_cost=inputs.cash_rebate + upfront_support + lease_end_support,
        return_rate=at_maturity.return_rate,
        drivers=_profit_drivers(inputs, during_term, at_maturity, upfront_support),
    )


def worst_5pct_average(values: np.ndarray) -> float:
    """Average of the worst 5% of scenarios (also called CVaR or expected shortfall)."""
    count = max(1, len(values) // 20)
    return float(np.sort(values)[:count].mean())


def _discount_factors(inputs: LeaseInputs) -> np.ndarray:
    return (1 + inputs.abs_rate / 12) ** -np.arange(inputs.term_months + 1.0)


def _upfront_support(inputs: LeaseInputs) -> float:
    if inputs.support_settlement != UPFRONT:
        return 0.0
    return float(inputs.residual_subvention * _discount_factors(inputs)[-1])


def _monthly_hazard(lifetime_rate: np.ndarray | float, term: int) -> np.ndarray | float:
    return 1 - (1 - lifetime_rate) ** (1 / term)


def _term_outcome(inputs: LeaseInputs, scenarios: Scenarios, schedule: Schedule) -> _TermOutcome:
    term = inputs.term_months
    volatility = inputs.default_volatility
    default_shock = np.exp(volatility * scenarios.default_z - volatility**2 / 2)
    default_hazard = _monthly_hazard(np.clip(inputs.default_rate * default_shock, 0, 1), term)
    total_loss_hazard = _monthly_hazard(inputs.total_loss_rate, term)

    monthly_survival = (1 - default_hazard) * (1 - total_loss_hazard)
    alive = monthly_survival ** np.arange(term + 1)[:, None]
    vehicle_value = _vehicle_value_path(inputs, scenarios)
    balance_due = schedule.lease_balance[1:, None] + _payments_after_signing(inputs)[:, None]

    repo_net = vehicle_value * (1 - inputs.repo_haircut) - inputs.repo_cost
    insurance_net = np.maximum(vehicle_value - inputs.insurance_deductible, 0)
    return _TermOutcome(
        alive=alive,
        default_share=alive[:-1] * default_hazard,
        total_loss_share=alive[:-1] * (1 - default_hazard) * total_loss_hazard,
        default_cash=_capped_recovery(repo_net, balance_due, inputs.deficiency_recovery),
        total_loss_cash=_capped_recovery(insurance_net, balance_due, inputs.gap_recovery),
    )


def _capped_recovery(proceeds: np.ndarray, balance: np.ndarray, gap_share: float) -> np.ndarray:
    """Proceeds plus the recovered share of any shortfall, never more than the balance."""
    shortfall = np.maximum(balance - proceeds, 0)
    return np.minimum(proceeds + gap_share * shortfall, balance)


def _payments_after_signing(inputs: LeaseInputs) -> np.ndarray:
    """Payments due in months 1..term; the last month has only the residual."""
    payments = np.full(inputs.term_months, monthly_payment(inputs))
    payments[-1] = 0.0
    return payments


def _used_value_changes(inputs: LeaseInputs, scenarios: Scenarios, months: np.ndarray) -> np.ndarray:
    if scenarios.market_paths is None:
        return simulated_changes(inputs, months, ndtr(scenarios.used_value_z))
    return changes_on_paths(inputs, months, scenarios.market_paths)


def _vehicle_value_path(inputs: LeaseInputs, scenarios: Scenarios) -> np.ndarray:
    """Average vehicle value in months 1..term, by scenario.

    From month 12 the value comes from uvpm where it covers the term. Before that, it falls
    smoothly from the selling price to the month-12 value.
    """
    months = np.arange(1, inputs.term_months + 1)
    starting_value = inputs.selling_price * (1 - inputs.first_day_depreciation)
    changes = _used_value_changes(inputs, scenarios, months)
    if inputs.value_by_age is None:
        elapsed = months[:, None] / inputs.term_months
        return starting_value * (inputs.trend_market_value / starting_value) ** elapsed * changes

    shocks = changes / expected_changes(inputs, months)[:, None]
    first_age = inputs.term_months + 1 - len(inputs.value_by_age)
    trend = (1 + inputs.market_trend) ** (np.arange(first_age, inputs.term_months + 1) / 12)
    modeled = (
        inputs.starting_market_value_pct * inputs.msrp * np.array(inputs.value_by_age) * trend)
    early = starting_value * (modeled[0] / starting_value) ** (np.arange(1, first_age) / first_age)
    return np.concatenate([early, modeled])[:, None] * shocks


def lease_end_market_value(inputs: LeaseInputs, scenarios: Scenarios) -> np.ndarray:
    """Average market value of cars reaching maturity, by scenario."""
    changes = _used_value_changes(inputs, scenarios, np.array([inputs.term_months]))
    return inputs.trend_market_value * changes[0]


def _maturity_market_values(inputs: LeaseInputs, scenarios: Scenarios) -> np.ndarray:
    """Market value at maturity, shape (scenarios, VEHICLE_POINTS)."""
    vehicle_z = ndtri((np.arange(VEHICLE_POINTS) + 0.5) / VEHICLE_POINTS)
    volatility = inputs.vehicle_volatility
    vehicle_spread = np.exp(volatility * vehicle_z - volatility**2 / 2)
    return lease_end_market_value(inputs, scenarios)[:, None] * vehicle_spread


def _returned_car_result(market_value: np.ndarray, contract_residual: float) -> np.ndarray:
    """Sale value less contract residual on a returned car; losses are full, gains are capped."""
    return np.minimum(market_value - contract_residual, MAX_RETURN_GAIN * contract_residual)


def _maturity_outcome(inputs: LeaseInputs, scenarios: Scenarios) -> _MaturityOutcome:
    market_value = _maturity_market_values(inputs, scenarios)
    contract_residual = inputs.contract_residual
    returned = return_rate(market_value, contract_residual, inputs.return_curve)

    support = inputs.oem_share_below_base * np.maximum(inputs.base_residual - market_value, 0)
    if inputs.support_settlement != UPFRONT:
        shortfall = np.maximum(contract_residual - market_value, 0)
        support = support + np.minimum(shortfall, inputs.residual_subvention)

    average_return_rate = returned.mean(axis=1)
    return _MaturityOutcome(
        return_rate=average_return_rate,
        residual_result=(returned * _returned_car_result(market_value, contract_residual)).mean(axis=1),
        disposal_result=average_return_rate * (inputs.disposition_fee - inputs.auction_cost),
        oem_support=(returned * support).mean(axis=1),
    )


def _monthly_cash(
    inputs: LeaseInputs, during_term: _TermOutcome, at_maturity: _MaturityOutcome,
) -> np.ndarray:
    """Lender cash by month 0..term, before the outlay, upfront support and ABS service."""
    cash = np.zeros_like(during_term.alive)
    cash[0] = monthly_payment(inputs)
    cash[1:] = (
        during_term.alive[1:] * _payments_after_signing(inputs)[:, None]
        + during_term.default_share * during_term.default_cash
        + during_term.total_loss_share * during_term.total_loss_cash
        - during_term.alive[:-1] * inputs.monthly_servicing_cost
    )
    maturity_cash = (
        inputs.contract_residual + at_maturity.residual_result
        + at_maturity.disposal_result + at_maturity.oem_support
    )
    cash[-1] += during_term.alive[-1] * maturity_cash
    return cash


def _capital_charge(inputs: LeaseInputs, schedule: Schedule, alive: np.ndarray) -> np.ndarray:
    """Return required above the ABS rate on the balance that ABS debt does not fund."""
    discount = _discount_factors(inputs)
    unearned_support = _upfront_support(inputs) / discount
    lender_funded = np.maximum(schedule.lease_balance - schedule.abs_debt - unearned_support, 0)
    monthly_excess_return = (inputs.required_return - inputs.abs_rate) / 12
    charge = lender_funded[:-1] * monthly_excess_return * discount[1:]
    return charge @ alive[:-1]


def _profit_drivers(
    inputs: LeaseInputs, during_term: _TermOutcome, at_maturity: _MaturityOutcome,
    upfront_support: float,
) -> dict[str, np.ndarray]:
    """Split net profit into additive parts, measured against every lease running to term."""
    discount = _discount_factors(inputs)
    payment = monthly_payment(inputs)
    later_value = remaining_value(
        payment, inputs.contract_residual, inputs.abs_rate / 12, inputs.term_months)
    value_due = (later_value[1:] + _payments_after_signing(inputs))[:, None]
    default_loss = during_term.default_share * (during_term.default_cash - value_due)
    total_loss = during_term.total_loss_share * (during_term.total_loss_cash - value_due)
    at_term = during_term.alive[-1] * discount[-1]
    every_scenario = np.ones(during_term.alive.shape[1])

    return {
        "Interest margin": (payment + later_value[0] - inputs.net_cap_cost) * every_scenario,
        "Acquisition fee": inputs.acquisition_fee * every_scenario,
        "Servicing": -inputs.monthly_servicing_cost * (discount[1:] @ during_term.alive[:-1]),
        "Defaults": discount[1:] @ default_loss,
        "Total losses": discount[1:] @ total_loss,
        "Residual result": at_term * at_maturity.residual_result,
        "Auction and fees": at_term * at_maturity.disposal_result,
        "OEM support": upfront_support + at_term * at_maturity.oem_support,
    }


def abs_coverage(inputs: LeaseInputs) -> pd.DataFrame:
    """Scheduled lease cash against ABS interest and principal, months 1..term."""
    debt = build_schedule(inputs).abs_debt
    closing_balance = np.append(debt[1:-1], 0.0)  # the balloon is repaid at maturity
    interest = debt[:-1] * inputs.abs_rate / 12
    principal = debt[:-1] - closing_balance
    lease_cash = _payments_after_signing(inputs)
    lease_cash[-1] = inputs.contract_residual
    return pd.DataFrame({
        "month": np.arange(1, inputs.term_months + 1),
        "lease_cash_due": lease_cash,
        "abs_interest": interest,
        "abs_principal": principal,
        "abs_balance": closing_balance,
        "coverage": lease_cash / (interest + principal),
    })


def severity_profile(inputs: LeaseInputs, scenarios: Scenarios) -> pd.DataFrame:
    """Lease share, return rate and gain or loss per returned car, by market vs. contract value."""
    market_value = _maturity_market_values(inputs, scenarios).ravel()
    returned = return_rate(market_value, inputs.contract_residual, inputs.return_curve)
    severity = market_value / inputs.contract_residual - 1
    leases = pd.DataFrame({
        "bucket": pd.cut(severity, SEVERITY_BUCKETS, labels=SEVERITY_LABELS),
        "returned": returned,
        "result": returned * _returned_car_result(market_value, inputs.contract_residual),
    })
    grouped = leases.groupby("bucket", observed=True)
    totals = grouped[["returned", "result"]].sum()
    counts = grouped.size()
    return pd.DataFrame({
        "severity": totals.index.astype(str),
        "share_of_leases": counts.to_numpy() / len(leases),
        "return_rate": (totals["returned"] / counts).to_numpy(),
        "result_per_returned_car": (totals["result"] / totals["returned"]).to_numpy(),
        "result_per_lease": totals["result"].to_numpy() / len(leases),
    })


def abs_balloon_cushion(inputs: LeaseInputs) -> float:
    """Fall in used values, from the trend, at which an average car just repays the ABS balloon."""
    lease_end_value = inputs.trend_market_value * expected_changes(inputs, np.array([inputs.term_months]))[0]
    return 1 - build_schedule(inputs).abs_debt[-1] / lease_end_value


def used_value_curve(inputs: LeaseInputs) -> pd.DataFrame:
    """Lender profit and return rate at fixed market-wide used-value changes."""
    rows = []
    for change in USED_VALUE_CHANGES:
        result = simulate(*at_used_value_change(inputs, change))
        rows.append({
            "change": change,
            "lender_profit": result.lender_profit[0],
            "return_rate": result.return_rate[0],
        })
    return pd.DataFrame(rows)
