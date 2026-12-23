import pandas as pd
import pytest

from scripts.build_vehicles import MIN_LEASES, vehicle_table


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
