"""Typical recent lease of each model, and its market value from the uvpm model.

The table is built by scripts/build_vehicles.py.
"""
from functools import cache

import numpy as np
import pandas as pd
from uvpm.config import MIN_AGE
from uvpm.data import add_features

from lease_engine.forecast import DATA_FOLDER, load_history, uvpm_model

VEHICLES_PATH = DATA_FOLDER / "vehicles.csv"


# First month with enough reliable sales. Nissan's prices before October 2018 are about a third of
# normal in the filings.
# The average vehicle starts there too, when all makers but electric vehicles have enough sales.
HISTORY_START = {
    "EV": "2020-01", "FORD": "2017-04", "GM": "2017-04", "NISSAN": "2018-10", "TOYOTA": "2018-04",
}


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
    table["market_value_pct"] = uvpm_model().predict(cars)["retention"].round(3)
    has_sales = cars["make_model"].isin(uvpm_model().known_models.categories)
    table["warning"] = np.select([cars["group"] == "EV", ~has_sales], ["ev", "no_sales"], "")
    table["vehicle"] = cars["make_model"].str.replace("^LINC ", "LINCOLN ", regex=True)
    return table.set_index(["vehicle", "term"])


def _typical_leases(vehicle: str | None, term_months: int) -> pd.DataFrame:
    """The vehicle's row for this term, or every vehicle's; empty at terms uvpm does not cover."""
    table = load_vehicles().reset_index()
    return table[(table["term"] == term_months) & ((table["vehicle"] == vehicle) | (vehicle is None))]


def average_market_value_pct(term_months: int) -> float | None:
    """Today's value for the average vehicle, weighted by recent leases; None if not covered."""
    typical = _typical_leases(None, term_months)
    if typical.empty:
        return None
    return round(float(np.average(typical["market_value_pct"], weights=typical["leases"])), 3)


def _average_values(typical: pd.DataFrame, ages: np.ndarray, sale_months: np.ndarray) -> np.ndarray:
    """uvpm value / MSRP at each pair of age and sale month, averaged over vehicles by leases."""
    cars = _lease_end_cars(typical)
    cars = cars.loc[cars.index.repeat(len(ages))].reset_index(drop=True)
    cars["age"] = np.tile(ages, len(typical))
    cars["sale_month"] = np.tile(sale_months, len(typical))
    values = uvpm_model().predict(cars)["retention"].to_numpy().reshape(len(typical), len(ages))
    return np.average(values, axis=0, weights=typical["leases"])


@cache
def value_by_month(vehicle: str | None, term_months: int) -> pd.Series:
    """Lease-end value of a vehicle, past and forecast, relative to the forecast's first month.

    `vehicle` None means the average of all vehicles. From uvpm: actual price levels for the
    vehicle's maker until its data ends, then a gradual return to that maker's average. Both
    include the season.
    """
    typical = _typical_leases(vehicle, term_months)
    group = "NISSAN" if vehicle is None else _lease_end_cars(typical)["group"].iloc[0]
    start = load_history().index[-1]
    months = pd.period_range(HISTORY_START[group], start + term_months, freq="M")
    values = _average_values(
        typical, np.full(len(months), term_months), np.array([_month_number(m) for m in months]))
    values = pd.Series(values, index=months)
    return values / values[start]


@cache
def value_by_age(vehicle: str | None, term_months: int) -> tuple[float, ...]:
    """Value of a car leased today at ages 12..term, relative to a lease-end car's value today."""
    ages = np.arange(MIN_AGE, term_months + 1)
    start = _month_number(load_history().index[-1])
    typical = _typical_leases(vehicle, term_months)
    today = _average_values(typical, np.array([term_months]), np.array([start]))
    return tuple(_average_values(typical, ages, start + ages) / today)


def market_groups(vehicle: str | None, term_months: int) -> tuple[tuple[str, float], ...]:
    """uvpm maker groups of the vehicle, or of every vehicle weighted by leases."""
    typical = _typical_leases(vehicle, term_months)
    leases = typical["leases"].groupby(_lease_end_cars(typical)["group"]).sum()
    return tuple((leases / leases.sum()).items())


def vehicle_names(term_months: int) -> list[str]:
    """Models with enough recent leases of this term."""
    table = load_vehicles()
    return sorted(table.index[table.index.get_level_values("term") == term_months]
                  .get_level_values("vehicle"))
