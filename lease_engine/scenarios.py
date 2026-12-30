"""Used-value and default scenarios, and lessee return behavior."""
from dataclasses import dataclass, replace

import numpy as np
from scipy.special import ndtri
from scipy.stats import rankdata

from lease_engine.deal import LeaseInputs
from lease_engine.forecast import SCENARIO_COUNT, SEED, market_paths

USED_VALUE_CHANGES = np.linspace(-0.50, 0.50, 41)


@dataclass(frozen=True)
class Scenarios:
    """Shocks that hit every lease in the program at once.

    With market_paths, used_value_z is only the rank of each path at lease end, as a normal score.
    """
    used_value_z: np.ndarray
    default_z: np.ndarray
    market_paths: np.ndarray | None = None  # shape (months 0..term, scenarios)


def draw_scenarios(inputs: LeaseInputs) -> Scenarios:
    """The fixed seed lets two offers be compared under identical market conditions."""
    generator = np.random.default_rng(SEED)
    correlation = inputs.used_value_default_correlation
    used_value_z = generator.standard_normal(SCENARIO_COUNT)
    independent_z = generator.standard_normal(SCENARIO_COUNT)
    paths = None
    if inputs.market_groups is not None:
        paths = market_paths(inputs)
        used_value_z = ndtri((rankdata(paths[-1]) - 0.5) / SCENARIO_COUNT)
    default_z = correlation * used_value_z + np.sqrt(1 - correlation**2) * independent_z
    return Scenarios(used_value_z, default_z, paths)


def at_used_value_change(inputs: LeaseInputs, change: float) -> tuple[LeaseInputs, Scenarios]:
    """One scenario where market-wide used values land `change` away from the trend.

    Car-to-car variation stays; market-wide and default uncertainty are switched off.
    """
    fixed_inputs = replace(
        inputs,
        starting_market_value_pct=inputs.starting_market_value_pct * (1 + change),
        forecast_width=0.0,
        default_volatility=0.0,
    )
    return fixed_inputs, Scenarios(np.zeros(1), np.zeros(1))


def return_rate(
    market_value: np.ndarray, contract_residual: float,
    return_curve: tuple[tuple[float, float], ...],
) -> np.ndarray:
    """Share of lessees who return the car, by market value relative to contract residual."""
    severities, rates = zip(*return_curve)
    return np.interp(market_value / contract_residual - 1, severities, rates)
