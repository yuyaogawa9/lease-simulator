"""Typical recent lease of each model, and its market value from the uvpm model.

The table is built by scripts/build_vehicles.py.
"""
from functools import cache

import numpy as np
import pandas as pd
from uvpm.data import add_features
from uvpm.model import RetentionModel

from lease_engine.forecast import DATA_FOLDER, load_history

VEHICLES_PATH = DATA_FOLDER / "vehicles.csv"


@cache
def load_vehicles() -> pd.DataFrame:
    """Typical lease by (vehicle, term), with today's market value and any warning about it."""
    table = pd.read_csv(VEHICLES_PATH)
    leases = add_features(pd.DataFrame({
        "vehicleManufacturerName": table["make"], "vehicleModelName": table["model"],
        "vehicleModelYear": np.nan,  # unknown, so uvpm uses its median
        "vehicleValueAmount": table["msrp"], "originalLoanTerm": table["term"],
        "baseResidualAmount": table["base_residual_pct"] * table["msrp"],
        "contractResidualAmount": table["contract_residual_pct"] * table["msrp"],
        "originalLoanAmount": table["cap_cost_pct"] * table["msrp"],
        "originationDate": pd.Timestamp("2025-01-01"),  # not used: age and sale month are set below
    }))
    # A lease-end car sold in the month the used-value forecast starts from. The simulator then
    # adds the trend, the season and the uncertainty, so none of them is counted twice.
    leases["age"] = table["term"]
    leases["sale_month"] = (load_history().index[-1] - pd.Period("2000-01", freq="M")).n
    model = RetentionModel.load()
    table["market_value_pct"] = model.predict(leases)["retention"].round(3)
    has_sales = leases["make_model"].isin(model.known_models.categories)
    table["warning"] = np.select([leases["group"] == "EV", ~has_sales], ["ev", "no_sales"], "")
    table["group"] = leases["group"]
    table["vehicle"] = leases["make_model"].str.replace("^LINC ", "LINCOLN ", regex=True)
    return table.set_index(["vehicle", "term"])


def vehicle_names(term_months: int) -> list[str]:
    """Models with enough recent leases of this term."""
    table = load_vehicles()
    return sorted(table.index[table.index.get_level_values("term") == term_months]
                  .get_level_values("vehicle"))
