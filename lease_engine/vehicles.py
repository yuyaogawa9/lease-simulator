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


# First month with enough reliable sales. Nissan's prices before October 2018 are about a third of
# normal in the filings.
HISTORY_START = {
    "EV": "2020-01", "FORD": "2017-04", "GM": "2017-04", "NISSAN": "2018-10", "TOYOTA": "2018-04",
}


@cache
def _model() -> RetentionModel:
    return RetentionModel.load()


def _lease_end_cars(table: pd.DataFrame) -> pd.DataFrame:
    """uvpm features of each vehicle at the end of its lease term, sold in the forecast's first month.

    The simulator then adds the trend and the uncertainty, so neither is counted twice.
    """
    cars = add_features(pd.DataFrame({
        "vehicleManufacturerName": table["make"], "vehicleModelName": table["model"],
        "vehicleModelYear": np.nan,  # unknown, so uvpm uses its median
        "vehicleValueAmount": table["msrp"], "originalLoanTerm": table["term"],
        "baseResidualAmount": table["base_residual_pct"] * table["msrp"],
        "contractResidualAmount": table["contract_residual_pct"] * table["msrp"],
        "originalLoanAmount": table["cap_cost_pct"] * table["msrp"],
        "originationDate": pd.Timestamp("2025-01-01"),  # not used: age and sale month are set below
    }))
    cars["age"] = table["term"]
    cars["sale_month"] = _month_number(load_history().index[-1])
    return cars


def _month_number(month: pd.Period) -> int:
    return (month - pd.Period("2000-01", freq="M")).n


@cache
def load_vehicles() -> pd.DataFrame:
    """Typical lease by (vehicle, term), with today's market value and any warning about it."""
    table = pd.read_csv(VEHICLES_PATH)
    cars = _lease_end_cars(table)
    table["market_value_pct"] = _model().predict(cars)["retention"].round(3)
    has_sales = cars["make_model"].isin(_model().known_models.categories)
    table["warning"] = np.select([cars["group"] == "EV", ~has_sales], ["ev", "no_sales"], "")
    table["vehicle"] = cars["make_model"].str.replace("^LINC ", "LINCOLN ", regex=True)
    return table.set_index(["vehicle", "term"])


@cache
def value_by_month(vehicle: str, term_months: int) -> pd.Series:
    """Value of this vehicle at the end of its term, past and forecast, relative to the forecast's start.

    From uvpm: actual price levels for the vehicle's maker until its data ends, then a gradual
    return to that maker's average. Both include the season.
    """
    car = _lease_end_cars(load_vehicles().loc[[(vehicle, term_months)]].reset_index())
    start = load_history().index[-1]
    months = pd.period_range(HISTORY_START[car["group"].iloc[0]], start + term_months, freq="M")
    cars = car.loc[car.index.repeat(len(months))].reset_index(drop=True)
    cars["sale_month"] = [_month_number(month) for month in months]
    values = pd.Series(_model().predict(cars)["retention"].to_numpy(), index=months)
    return values / values[start]


def vehicle_names(term_months: int) -> list[str]:
    """Models with enough recent leases of this term."""
    table = load_vehicles()
    return sorted(table.index[table.index.get_level_values("term") == term_months]
                  .get_level_values("vehicle"))
