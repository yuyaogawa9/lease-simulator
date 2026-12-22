import pandas as pd
import pytest

from scripts.build_residuals import residual_table


def test_residual_table_takes_the_median_share_of_msrp_for_each_known_term():
    leases = pd.DataFrame({
        "term": [36, 36, 36, 24, 30],
        "msrp": [100.0, 200.0, 100.0, 100.0, 100.0],
        "contract_residual": [60.0, 124.0, 90.0, 70.0, 65.0],
        "base_residual": [50.0, 104.0, 55.0, 60.0, 65.0],
    })
    table = residual_table(leases)
    assert list(table.index) == [24, 36]
    assert table.loc[36, "contract"] == pytest.approx(0.62)
    assert table.loc[36, "base"] == pytest.approx(0.52)
    assert table.loc[36, "leases"] == 3
