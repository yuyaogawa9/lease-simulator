import numpy as np
import pandas as pd
import pytest

from scripts.build_return_curve import add_market_value, return_table


def make_leases(count: int = 40_000) -> pd.DataFrame:
    """Two models with known retention, in two quarters where used values differ by 20%."""
    generator = np.random.default_rng(1)
    model = generator.choice(["A", "B"], count)
    quarter = generator.choice(["2020Q1", "2022Q1"], count)
    retention = np.where(model == "A", 0.60, 0.40) * np.where(quarter == "2022Q1", 1.2, 1.0)
    msrp = generator.uniform(20_000, 60_000, count)
    is_returned = generator.random(count) < 0.5
    sale_price = retention * msrp * np.exp(generator.normal(0, 0.05, count) - 0.05**2 / 2)
    return pd.DataFrame({
        "make": "M", "model": model, "lease_years": 3, "quarter": quarter, "msrp": msrp,
        "is_returned": is_returned, "sale_price": np.where(is_returned, sale_price, 0.0),
        "true_value": retention * msrp,
    })


def test_market_value_is_recovered_for_cars_without_a_sale_price():
    leases = add_market_value(make_leases())
    bought = leases[~leases["is_returned"]]
    np.testing.assert_allclose(bought["market_value"], bought["true_value"], rtol=0.01)


def test_return_table_groups_by_nearest_severity_and_pools_the_tails():
    leases = pd.DataFrame({
        "market_value": [40.0, 72.0, 98.0, 103.0, 126.0, 190.0],
        "contract_residual": 100.0,
        "is_returned": [True, True, True, False, True, False],
    })
    table = return_table(leases)
    assert table.loc[-0.3, "return_rate"] == 1.0   # 40 and 72
    assert table.loc[0.0, "return_rate"] == 0.5    # 98 and 103
    assert table.loc[0.3, "return_rate"] == 0.5    # 126 and 190
    assert table["leases"].sum() == 6


def test_returns_fall_as_market_value_rises_in_the_preset_curve():
    from lease_engine.presets import RETURN_CURVE
    rates = [rate for _, rate in RETURN_CURVE]
    assert rates == sorted(rates, reverse=True)
    assert dict(RETURN_CURVE)[0.0] == pytest.approx(0.367)
