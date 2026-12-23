"""Used-value forecast: actual history, and simulated changes from its latest point.

Built by scripts/build_forecast.py. The simulated changes have no trend or season: the trend is
an input, and the season comes from the history.
"""
from functools import cache
from pathlib import Path

import numpy as np
import pandas as pd

from lease_engine.deal import LeaseInputs

DATA_FOLDER = Path(__file__).resolve().parent.parent / "data"
HISTORY_PATH = DATA_FOLDER / "used_value_history.csv"
FORECAST_PATH = DATA_FOLDER / "used_value_forecast.csv"


@cache
def load_history() -> pd.Series:
    """Used values by month, relative to the level the forecast starts from."""
    history = pd.read_csv(HISTORY_PATH, index_col="month")["relative_value"]
    history.index = pd.PeriodIndex(history.index, freq="M")
    return history


@cache
def _load_forecast() -> tuple[np.ndarray, np.ndarray]:
    """Percentiles, and the simulated log change by month (rows) and percentile (columns)."""
    table = pd.read_csv(FORECAST_PATH, index_col="month")
    return table.columns.astype(float).to_numpy(), table.to_numpy()


@cache
def _seasonal_pattern() -> pd.Series:
    """Typical log level of used values by calendar month, without the trend.

    The median year is used so that the 2021-22 price spike does not set the pattern.
    """
    changes = np.log(load_history()).diff().dropna()
    typical = changes.groupby(changes.index.month).median()
    return (typical - typical.mean()).cumsum()


def seasonal_factor(months: np.ndarray) -> np.ndarray:
    """Seasonal price level in each forecast month, relative to the forecast's first month."""
    start = load_history().index[-1]
    pattern = _seasonal_pattern()
    calendar_months = pd.PeriodIndex(start + months).month
    return np.exp(pattern.loc[calendar_months].to_numpy() - pattern.loc[start.month])


def expected_changes(inputs: LeaseInputs, months: np.ndarray) -> np.ndarray:
    """Used values relative to the trend line, without uncertainty: the vehicle's path or the season."""
    if inputs.value_path is None:
        return seasonal_factor(months)
    return np.array(inputs.value_path)[months]


def simulated_changes(
    inputs: LeaseInputs, months: np.ndarray, percentiles: np.ndarray,
) -> np.ndarray:
    """Used values relative to the trend line, shape (months, percentiles)."""
    table_percentiles, log_changes = _load_forecast()
    changes = [np.interp(percentiles, table_percentiles, log_changes[month]) for month in months]
    return expected_changes(inputs, months)[:, None] * np.exp(inputs.forecast_width * np.array(changes))


def market_value_range(inputs: LeaseInputs, percentiles: list[float]) -> pd.DataFrame:
    """Average market value of a lease-end car in months 0..term, one column per percentile."""
    months = np.arange(inputs.term_months + 1)
    trend = (1 + inputs.market_trend) ** (months / 12)
    changes = simulated_changes(inputs, months, np.array(percentiles))
    values = inputs.starting_market_value_pct * inputs.msrp * trend[:, None] * changes
    return pd.DataFrame(values, index=load_history().index[-1] + months, columns=percentiles)
