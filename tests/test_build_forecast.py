import numpy as np
import pandas as pd
import pytest

from scripts.build_forecast import (
    PERCENTILES, monthly_changes, percentile_table, remove_trend_and_season, simulate_paths,
)


def monthly(values: np.ndarray) -> pd.Series:
    return pd.Series(values, index=pd.period_range("2010-01", periods=len(values), freq="M"))


def test_independent_monthly_changes_grow_with_the_square_root_of_time():
    changes = monthly(np.random.default_rng(1).normal(0, 0.02, 3_000))
    paths = simulate_paths(changes)
    assert paths[:, 0].tolist() == [0.0] * len(paths)
    assert paths[:, 36].std() == pytest.approx(0.02 * 6, rel=0.05)


def test_a_steady_trend_and_yearly_price_cycle_are_not_counted_as_risk():
    changes = monthly(0.01 + 0.03 * np.sin(2 * np.pi * np.arange(120) / 12))
    assert np.abs(simulate_paths(remove_trend_and_season(changes))).max() < 1e-9


def test_percentile_table_keeps_the_worst_5_percent_average():
    paths = np.random.default_rng(1).normal(0, 0.15, (100_000, 2))
    simulated = np.sort(paths[:, 1])[:5_000].mean()
    draws = np.interp((np.arange(10_000) + 0.5) / 10_000, PERCENTILES, percentile_table(paths).loc[1])
    assert draws[:500].mean() == pytest.approx(simulated, rel=0.01)


def test_index_skips_months_with_too_few_sales():
    month = pd.PeriodIndex(["2020-01"] * 80 + ["2020-02"] * 45, freq="M")
    group = ["A"] * 40 + ["B"] * 40 + ["A"] * 40 + ["B"] * 5
    market = pd.Series([0.0] * 80 + [0.1] * 40 + [0.9] * 5)
    sold = pd.DataFrame({"month": month, "group": group})
    changes = monthly_changes(sold, market, pd.Series({"A": 0.5, "B": 0.5}))
    assert changes.tolist() == pytest.approx([0.1])
