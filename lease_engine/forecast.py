"""Used-value forecast: actual history, and simulated changes from its latest point.

At terms uvpm covers, each scenario is a month-by-month path of the uvpm market index. At 60
months it is a percentile of the saved simulation from scripts/build_forecast.py. Neither has a
trend or season: the trend is an input, and the season comes from uvpm or the history.
"""
from functools import cache
from pathlib import Path

import numpy as np
import pandas as pd
from uvpm.data import month_number
from uvpm.model import RetentionModel, from_logit, to_logit

from lease_engine.deal import LeaseInputs

DATA_FOLDER = Path(__file__).resolve().parent.parent / "data"
HISTORY_PATH = DATA_FOLDER / "used_value_history.csv"
FORECAST_PATH = DATA_FOLDER / "used_value_forecast.csv"

SCENARIO_COUNT = 10_000
SEED = 7
BLOCK_MONTHS = 12     # long enough to keep slumps and recoveries together
SHOCK_PERSISTENCE = 0.98  # monthly; slower to fade than uvpm's 0.95, which makes slumps look too mild
LONGEST_PATH = 48     # the longest term uvpm covers
MAKERS = ["FORD", "GM", "NISSAN", "TOYOTA"]
INDEX_START = "2018-10"  # the first month with reliable prices for all four makers


@cache
def uvpm_model() -> RetentionModel:
    return RetentionModel.load()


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


def _month_number(month: str | pd.Period) -> int:
    return int(month_number(pd.Series([pd.Period(month, freq="M").to_timestamp()]))[0])


@cache
def _market_shocks() -> tuple[pd.DataFrame, pd.Series]:
    """Past monthly surprises in uvpm's market index by group, and how much of a gap persists.

    Electric vehicles get the average maker's surprises, and they never fade: their own index has
    mostly fallen, so it says little about risk, and uvpm has no average for it to return to.
    """
    index = uvpm_model().market_history[MAKERS].loc[_month_number(INDEX_START):].interpolate()
    index["EV"] = index.mean(axis=1)
    persistence = pd.Series(SHOCK_PERSISTENCE, index=index.columns)
    persistence["EV"] = 1.0
    gap = index - index.mean()
    shocks = (gap - persistence * gap.shift()).dropna()
    # Drop each calendar month's average, so neither trend nor season is mistaken for risk
    return shocks - shocks.groupby(shocks.index % 12).transform("mean"), persistence


@cache
def _simulated_market() -> dict[str, np.ndarray]:
    """Each group's index relative to uvpm's forecast, shape (months 0..LONGEST_PATH, scenarios).

    Joins randomly chosen 12-month stretches of surprises. Every group uses the same stretches, so
    makers move together as they have in the past. Months uvpm has already seen have no surprise.
    """
    shocks, persistence = _market_shocks()
    generator = np.random.default_rng(SEED)
    known_months = uvpm_model().last_month - _month_number(load_history().index[-1])
    paths = np.zeros((LONGEST_PATH + 1, SCENARIO_COUNT, len(shocks.columns)))
    for month in range(known_months + 1, LONGEST_PATH + 1):
        step = (month - known_months - 1) % BLOCK_MONTHS
        if step == 0:
            start = generator.integers(0, len(shocks) - BLOCK_MONTHS + 1, SCENARIO_COUNT)
        paths[month] = persistence.to_numpy() * paths[month - 1] + shocks.to_numpy()[start + step]
    return {group: paths[:, :, i] for i, group in enumerate(shocks.columns)}


def market_paths(inputs: LeaseInputs) -> np.ndarray:
    """uvpm's market index relative to its forecast, shape (months 0..term, scenarios)."""
    market = _simulated_market()
    paths = sum(weight * market[group] for group, weight in inputs.market_groups)
    return paths[:inputs.term_months + 1]


def changes_on_paths(inputs: LeaseInputs, months: np.ndarray, paths: np.ndarray) -> np.ndarray:
    """Used values relative to the trend line, shape (months, scenarios), from market_paths()."""
    expected = expected_changes(inputs, months)[:, None]
    # The index moves uvpm's logit of retention, so a change matters less for a high-value car
    retention = np.minimum(inputs.starting_market_value_pct * expected, 1.4)
    return expected * from_logit(to_logit(retention) + inputs.forecast_width * paths[months]) / retention


def simulated_changes(
    inputs: LeaseInputs, months: np.ndarray, percentiles: np.ndarray,
) -> np.ndarray:
    """Used values relative to the trend line, shape (months, percentiles), without uvpm."""
    table_percentiles, log_changes = _load_forecast()
    changes = [np.interp(percentiles, table_percentiles, log_changes[month]) for month in months]
    return expected_changes(inputs, months)[:, None] * np.exp(inputs.forecast_width * np.array(changes))


def market_value_range(inputs: LeaseInputs, percentiles: list[float]) -> pd.DataFrame:
    """Average market value of a lease-end car in months 0..term, one column per percentile."""
    months = np.arange(inputs.term_months + 1)
    trend = (1 + inputs.market_trend) ** (months / 12)
    if inputs.market_groups is None:
        changes = simulated_changes(inputs, months, np.array(percentiles))
    else:
        paths = changes_on_paths(inputs, months, market_paths(inputs))
        changes = np.quantile(paths, percentiles, axis=1).T
    values = inputs.starting_market_value_pct * inputs.msrp * trend[:, None] * changes
    return pd.DataFrame(values, index=load_history().index[-1] + months, columns=percentiles)
