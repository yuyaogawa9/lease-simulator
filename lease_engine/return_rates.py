"""Return, default and total-loss rates by maker group and lease term, from rr_model.

The table is built by rr_model: python -m rr_model.training table --out data/return_rates.csv
"""
from functools import cache

import pandas as pd

from lease_engine.forecast import DATA_FOLDER

RETURN_RATES_PATH = DATA_FOLDER / "return_rates.csv"


@cache
def _load_table() -> pd.DataFrame:
    return pd.read_csv(RETURN_RATES_PATH, index_col=["group", "term"])


def lease_end_rates(group: str, term_months: int) -> dict:
    """LeaseInputs fields for a maker group, or for all makers if the group has too few leases.

    Empty at terms the table does not cover, so the starting values stay as they are.
    """
    table = _load_table()
    if (group, term_months) not in table.index:
        group = "ALL"
    if (group, term_months) not in table.index:
        return {}
    row = table.loc[(group, term_months)]
    curve = row.drop(["default", "loss"])
    return {
        "return_curve": tuple((float(severity), float(rate)) for severity, rate in curve.items()),
        "default_rate": float(row["default"]),
        "total_loss_rate": float(row["loss"]),
    }
