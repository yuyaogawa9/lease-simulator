import pandas as pd
import pytest

from scripts.build_vehicles import MIN_LEASES, customer_table, vehicle_table


def test_vehicle_table_takes_medians_and_drops_rare_models():
    common = pd.DataFrame({
        "make": "FORD", "model": " escape ", "term": 36.0, "msrp": [100.0, 200.0] * MIN_LEASES,
        "base_residual": [50.0, 100.0] * MIN_LEASES, "contract_residual": [60.0, 120.0] * MIN_LEASES,
        "cap_cost": [90.0, 180.0] * MIN_LEASES,
    })
    rare = common.head(MIN_LEASES - 1).assign(model="GT")
    table = vehicle_table(pd.concat([common, rare]))
    assert table["model"].tolist() == ["ESCAPE"]
    row = table.iloc[0]
    assert (row["msrp"], row["leases"]) == (150, 2 * MIN_LEASES)
    assert row["base_residual_pct"] == pytest.approx(0.5)
    assert row["contract_residual_pct"] == pytest.approx(0.6)
    assert row["cap_cost_pct"] == pytest.approx(0.9)


def test_customer_table_splits_by_score_then_price():
    count = 300
    leases = pd.DataFrame({
        "make": "FORD", "model": "ESCAPE", "term": 36.0, "msrp": 100.0, "base_residual": 50.0,
        "contract_residual": 60.0, "cap_cost": [80.0, 90.0, 100.0] * (count // 3),
        "credit_score": [500.0 + n for n in range(count)], "payment_to_income": 0.1,
    })
    table = customer_table(leases, vehicle_table(leases))
    assert (len(table), table["leases"].sum()) == (30, count)
    assert table.groupby("score_band")["credit_score"].mean().is_monotonic_increasing
    assert table["price_to_msrp"].tolist() == [0.8, 0.9, 1.0] * 10
    assert (table["payment_to_income"] == 0.1).all()
