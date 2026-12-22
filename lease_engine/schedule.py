"""Lease balance and duration-matched ABS debt, by month.

Index m is the position just after the payment due at month m. Payments are in advance,
so the first is collected at signing (m = 0) and the last at m = term - 1.
"""
from dataclasses import dataclass

import numpy as np
from scipy.optimize import brentq

from lease_engine.deal import LeaseInputs, monthly_payment

YIELD_BRACKET = (-0.05, 0.20)  # monthly rates that contain any plausible lease yield


@dataclass(frozen=True)
class Schedule:
    lease_balance: np.ndarray
    abs_debt: np.ndarray


def remaining_value(payment: float, balloon: float, monthly_rate: float, term: int) -> np.ndarray:
    """Present value, just after each month's payment, of later payments and the balloon."""
    values = np.empty(term + 1)
    values[term] = balloon
    for month in range(term - 1, -1, -1):
        next_payment = payment if month + 1 < term else 0.0
        values[month] = (values[month + 1] + next_payment) / (1 + monthly_rate)
    return values


def implied_monthly_yield(inputs: LeaseInputs) -> float:
    """Rate at which payments plus the contract residual repay the net cap cost."""
    payment = monthly_payment(inputs)

    def pricing_gap(rate: float) -> float:
        value = remaining_value(payment, inputs.contract_residual, rate, inputs.term_months)
        return payment + value[0] - inputs.net_cap_cost

    return brentq(pricing_gap, *YIELD_BRACKET, xtol=1e-14)


def build_schedule(inputs: LeaseInputs) -> Schedule:
    payment = monthly_payment(inputs)
    term = inputs.term_months
    lease_balance = remaining_value(
        payment, inputs.contract_residual, implied_monthly_yield(inputs), term)
    # ABS investors advance against the lower of base and contract residual.
    funded_residual = min(inputs.base_residual, inputs.contract_residual)
    securitized_value = remaining_value(payment, funded_residual, inputs.abs_rate / 12, term)
    return Schedule(lease_balance, inputs.advance_rate * securitized_value)
