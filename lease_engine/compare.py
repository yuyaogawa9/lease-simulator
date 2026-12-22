"""Cash vs. residual support at the same customer payment, and break-even points."""
from collections.abc import Callable
from dataclasses import dataclass, replace

import numpy as np
import pandas as pd
from scipy.optimize import brentq

from lease_engine.deal import LeaseInputs, equal_payment_subvention, monthly_payment
from lease_engine.profit import ProgramResult, simulate, worst_5pct_average
from lease_engine.scenarios import USED_VALUE_CHANGES, at_used_value_change, draw_scenarios

APR_GRID = np.linspace(0.0, 0.25, 26)
LOWEST_BASE_RESIDUAL_PCT = 0.10
MIX_STEPS = 11


@dataclass(frozen=True)
class OfferComparison:
    cash_inputs: LeaseInputs
    residual_inputs: LeaseInputs
    cash_result: ProgramResult
    residual_result: ProgramResult

    @property
    def residual_win_rate(self) -> float:
        """Share of scenarios where residual support leaves lender plus OEM better off."""
        is_better = self.residual_result.combined_profit > self.cash_result.combined_profit
        return float(is_better.mean())


def offer_inputs(inputs: LeaseInputs, cash_equivalent: float, cash_share: float) -> LeaseInputs:
    """Same payment for every cash share: the rest of the incentive goes to the residual."""
    residual_part = equal_payment_subvention(cash_equivalent * (1 - cash_share), inputs)
    return replace(
        inputs, cash_rebate=cash_equivalent * cash_share, residual_subvention=residual_part)


def compare_offers(inputs: LeaseInputs, cash_equivalent: float) -> OfferComparison:
    cash_inputs = offer_inputs(inputs, cash_equivalent, cash_share=1.0)
    residual_inputs = offer_inputs(inputs, cash_equivalent, cash_share=0.0)
    scenarios = draw_scenarios(inputs)
    return OfferComparison(
        cash_inputs, residual_inputs,
        simulate(cash_inputs, scenarios), simulate(residual_inputs, scenarios))


def mix_curve(inputs: LeaseInputs, cash_equivalent: float) -> pd.DataFrame:
    """Expected and worst-case results as the incentive moves from residual to cash."""
    scenarios = draw_scenarios(inputs)
    rows = []
    for cash_share in np.linspace(0.0, 1.0, MIX_STEPS):
        offer = offer_inputs(inputs, cash_equivalent, cash_share)
        result = simulate(offer, scenarios)
        rows.append({
            "cash_share": cash_share,
            "cash_rebate": offer.cash_rebate,
            "residual_subvention": offer.residual_subvention,
            "payment": monthly_payment(offer),
            "expected_lender": result.lender_profit.mean(),
            "expected_oem_cost": result.oem_cost.mean(),
            "expected_combined": result.combined_profit.mean(),
            "worst_5pct_combined": worst_5pct_average(result.combined_profit),
        })
    return pd.DataFrame(rows)


def residual_advantage(inputs: LeaseInputs, cash_equivalent: float, change: float) -> float:
    """Combined profit gained by using residual support instead of cash, at one market level."""
    cash = offer_inputs(inputs, cash_equivalent, cash_share=1.0)
    residual = offer_inputs(inputs, cash_equivalent, cash_share=0.0)
    cash_result = simulate(*at_used_value_change(cash, change))
    residual_result = simulate(*at_used_value_change(residual, change))
    return float(residual_result.combined_profit[0] - cash_result.combined_profit[0])


def find_crossover(inputs: LeaseInputs, cash_equivalent: float) -> float | None:
    """Used-value change where both offers cost the same; None if one always wins."""
    return nearest_crossing(
        lambda change: residual_advantage(inputs, cash_equivalent, change),
        USED_VALUE_CHANGES, current=0.0)


def describe_crossover(inputs: LeaseInputs, cash_equivalent: float) -> str:
    if cash_equivalent == 0:
        return "Both offers are identical: there is no incentive to compare."
    is_residual_cheaper = residual_advantage(inputs, cash_equivalent, 0.0) > 0
    winner = "residual support" if is_residual_cheaper else "cash"
    verdict = f"If used values land as expected, {winner} is cheaper."
    crossover = find_crossover(inputs, cash_equivalent)
    if crossover is None:
        limit = f"{USED_VALUE_CHANGES[-1]:.0%}"
        return f"{verdict} No crossover found for used-value changes up to ±{limit}."
    direction = "below" if crossover < 0 else "above"
    return f"{verdict} That flips if they land more than {abs(crossover):.1%} {direction} expectation."


def break_even_apr(inputs: LeaseInputs) -> float | None:
    return nearest_crossing(
        lambda apr: _expected_lender_profit(replace(inputs, apr=apr)), APR_GRID, inputs.apr)


def break_even_base_residual(inputs: LeaseInputs) -> float | None:
    """Base residual (% of MSRP) with zero expected profit, holding market value fixed."""
    residual_limit = (inputs.net_cap_cost - inputs.residual_subvention) / inputs.msrp
    highest = min(1.0, residual_limit - 0.001)
    return nearest_crossing(
        lambda pct: _expected_lender_profit(replace(inputs, base_residual_pct=pct)),
        np.linspace(LOWEST_BASE_RESIDUAL_PCT, highest, 26), inputs.base_residual_pct)


def break_even_used_value_change(inputs: LeaseInputs) -> float | None:
    return nearest_crossing(
        lambda change: float(simulate(*at_used_value_change(inputs, change)).lender_profit[0]),
        USED_VALUE_CHANGES, current=0.0)


def nearest_crossing(
    function: Callable[[float], float], grid: np.ndarray, current: float,
) -> float | None:
    """Root closest to `current`, searching between sign changes on the grid."""
    values = np.array([function(point) for point in grid])
    is_sign_change = values[:-1] * values[1:] < 0
    roots = [float(point) for point in grid[values == 0]]
    for index in np.flatnonzero(is_sign_change):
        roots.append(brentq(function, grid[index], grid[index + 1], xtol=1e-8))
    if not roots:
        return None
    return min(roots, key=lambda root: abs(root - current))


def _expected_lender_profit(inputs: LeaseInputs) -> float:
    return float(simulate(inputs, draw_scenarios(inputs)).lender_profit.mean())
