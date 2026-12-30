"""Residual gain or loss when leases can end in any month, from rr_model's monthly chances.

The rest of the engine settles every return and buyout at maturity. Here each used-value path runs
through the monthly chances, so cars bought out early never reach a residual loss, and cars returned
early sell at that month's value.
"""
from dataclasses import dataclass, replace

import numpy as np
import pandas as pd
from scipy.special import ndtri

from lease_engine.deal import LeaseInputs
from lease_engine.profit import _returned_car_result, _vehicle_value_path
from lease_engine.return_rates import HAZARD_SEVERITIES, monthly_chances
from lease_engine.scenarios import Scenarios

VEHICLE_POINTS = 21  # evenly weighted points for car-to-car variation
STRESS_DROPS = [0.0, 0.10, 0.20, 0.30]
STRESS_MONTHS = 12   # used values fall evenly over this long, then stay down


@dataclass(frozen=True)
class MonthlyResult:
    """Shares and dollars are per lease signed."""
    residual_result: np.ndarray  # by scenario, not discounted; negative is a loss
    returned: np.ndarray         # average share returned in each month 1..term
    bought: np.ndarray           # average share bought out in each month 1..term


def simulate_monthly(
    inputs: LeaseInputs, scenarios: Scenarios, vehicle: str | None, credit_score: float,
    price_shift: float,
) -> MonthlyResult:
    chances = monthly_chances(inputs, vehicle, credit_score, price_shift)
    return _run(inputs, _vehicle_value_path(inputs, scenarios), chances)


def stress_table(
    inputs: LeaseInputs, vehicle: str | None, credit_score: float, price_shift: float,
) -> pd.DataFrame:
    """Residual result if used values fall below the forecast by each of STRESS_DROPS."""
    chances = monthly_chances(inputs, vehicle, credit_score, price_shift)
    certain = replace(inputs, forecast_width=0.0)
    forecast = _vehicle_value_path(certain, Scenarios(np.zeros(1), np.zeros(1)))
    progress = np.minimum(np.arange(1, inputs.term_months + 1) / STRESS_MONTHS, 1)[:, None]
    rows = []
    for drop in STRESS_DROPS:
        result = _run(inputs, forecast * (1 - drop * progress), chances)
        rows.append({
            "drop": drop, "returned": result.returned.sum(),
            "result_per_returned_car": result.residual_result[0] / result.returned.sum(),
            "result_per_lease": result.residual_result[0],
        })
    return pd.DataFrame(rows)


def _run(
    inputs: LeaseInputs, average_value: np.ndarray, chances: dict[str, np.ndarray],
) -> MonthlyResult:
    """average_value: average car's value, shape (months 1..term, scenarios).

    A customer who returns early still owes the remaining payments, so an early return is measured
    against the contract residual like any other.
    """
    vehicle_z = ndtri((np.arange(VEHICLE_POINTS) + 0.5) / VEHICLE_POINTS)
    volatility = inputs.vehicle_volatility
    spread = np.exp(volatility * vehicle_z - volatility**2 / 2)

    still_open = np.ones((average_value.shape[1], VEHICLE_POINTS))
    result = np.zeros(average_value.shape[1])
    returned, bought = np.zeros(inputs.term_months), np.zeros(inputs.term_months)
    for month, value in enumerate(average_value):
        market_value = value[:, None] * spread
        severity = market_value / inputs.contract_residual - 1
        ended = {name: still_open * np.interp(severity, HAZARD_SEVERITIES, chance[month])
                 for name, chance in chances.items()}
        car_result = _returned_car_result(market_value, inputs.contract_residual)
        result += (ended["return"] * car_result).mean(axis=1)
        returned[month], bought[month] = ended["return"].mean(), ended["payoff"].mean()
        still_open = still_open - sum(ended.values())
    return MonthlyResult(result, returned, bought)
