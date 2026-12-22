"""Forecast used values by Monte Carlo, starting from the latest auction prices.

Builds a monthly used-value index from auction sales, then simulates its next 60 months by
joining randomly chosen 12-month stretches of its history. Saves the history and the simulated
percentiles to data/, and prints the starting values for lease_engine/presets.py.

Run from the repo root: .venv/bin/python -m scripts.build_forecast
See DECISIONS.md for the method and its limits.
"""
import numpy as np
import pandas as pd

from lease_engine.forecast import FORECAST_PATH, HISTORY_PATH
from scripts.build_market_value import (
    BASE_TERM, RECENT_MONTHS, TERMS, recent_market_value, term_factors,
)
from scripts.build_return_curve import (
    MASTER_PATH, TABLE_YEARS, add_market_value, load_leases, price_effects, sold_cars,
)

MIN_SALES = 30        # a maker's month needs this many sales to count
START_MONTHS = 3      # the latest month alone has too few sales to start from
BLOCK_MONTHS = 12     # long enough to keep slumps and recoveries together
HORIZON = 60          # the longest lease term
PATHS = 100_000
SEED = 7
# Every half percent, plus finer points at both ends for the worst-5% results
PERCENTILES = np.concatenate([[0.0005], np.arange(1, 200) / 200, [0.9995]])


def monthly_changes(sold: pd.DataFrame, market: pd.Series, maker_weights: pd.Series) -> pd.Series:
    """Monthly log change in used values for a fixed mix of makers."""
    grouped = market.groupby([sold["month"], sold["group"]])
    index = grouped.first().where(grouped.size() >= MIN_SALES).unstack()
    changes = index.diff()
    weights = changes.notna() * maker_weights
    average = (changes.fillna(0) * weights).sum(axis=1) / weights.sum(axis=1)
    return average.dropna()


def remove_trend_and_season(changes: pd.Series) -> pd.Series:
    """Drop each calendar month's average change, so neither is mistaken for risk.

    lease_engine/forecast.py adds the season back.
    """
    return changes - changes.groupby(changes.index.month).transform("mean")


def simulate_paths(changes: pd.Series) -> np.ndarray:
    """Simulated log change after months 0..HORIZON, one row per path."""
    generator = np.random.default_rng(SEED)
    level = np.concatenate([[0.0], changes.cumsum()])
    paths = np.zeros((PATHS, HORIZON + 1))
    for elapsed in range(0, HORIZON, BLOCK_MONTHS):
        start = generator.integers(0, len(changes) - BLOCK_MONTHS + 1, PATHS)[:, None]
        steps = np.arange(1, BLOCK_MONTHS + 1)
        block = level[start + steps] - level[start]
        paths[:, elapsed + steps] = paths[:, [elapsed]] + block
    return paths


def percentile_table(paths: np.ndarray) -> pd.DataFrame:
    """Log change by month (rows) and percentile (columns)."""
    table = pd.DataFrame(np.quantile(paths, PERCENTILES, axis=0).T, columns=PERCENTILES.round(4))
    return table.rename_axis("month").round(4)


def main() -> None:
    leases = load_leases(MASTER_PATH)
    leases["month"] = leases["end"].dt.to_period("M")
    sold = sold_cars(leases)
    _, market, unexplained = price_effects(sold, ["group", "month"])
    changes = monthly_changes(sold, market, leases["group"].value_counts(normalize=True))

    index = changes.cumsum()
    start_level = index.tail(START_MONTHS).mean()
    history = np.exp(index - start_level).round(4).rename("relative_value").rename_axis("month")
    table = percentile_table(simulate_paths(remove_trend_and_season(changes)))
    HISTORY_PATH.parent.mkdir(exist_ok=True)
    history.to_csv(HISTORY_PATH)
    table.to_csv(FORECAST_PATH)
    print(f"Index: {index.index[0]} to {index.index[-1]}. Saved {HISTORY_PATH} and {FORECAST_PATH}\n")

    move = np.exp(start_level - index.tail(RECENT_MONTHS).mean())
    recent = recent_market_value(add_market_value(leases), BASE_TERM)
    print(f"{BASE_TERM}-month market value: {recent:.1%} of MSRP over the latest {RECENT_MONTHS} "
          f"months; the latest {START_MONTHS} months are {move - 1:+.1%} from that\n")
    starting = pd.DataFrame({"starting_market_value": recent * term_factors(leases) * move})
    simulated = np.exp(table.loc[TERMS, [0.05, 0.25, 0.5, 0.75, 0.95]])
    print("Starting value (% of MSRP) and simulated change by term")
    print(starting.join(simulated).round(3).to_string())
    is_recent = sold["end"].dt.year.between(*TABLE_YEARS)
    print(f"\nCar-to-car, {TABLE_YEARS[0]}-{TABLE_YEARS[1]}: {unexplained[is_recent].std():.3f}")


if __name__ == "__main__":
    main()
