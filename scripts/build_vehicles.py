"""Build data/vehicles.csv, the typical recent lease of each model, for the vehicle picker.

Run from the repo root: .venv/bin/python -m scripts.build_vehicles
See DECISIONS.md for the method and its limits.
"""
from pathlib import Path

import numpy as np
import pandas as pd

from lease_engine.return_rates import CREDIT_SCORE_RANGE, CUSTOMERS_PATH
from lease_engine.vehicles import VEHICLES_PATH
from scripts.build_market_value import TERMS
from scripts.build_residuals import COLUMNS, FIRST_ORIGINATION
from scripts.build_return_curve import MAKER_GROUPS, MASTER_PATH

MIN_LEASES = 100
SCORE_BANDS, PRICE_BANDS = 10, 3
VEHICLE_COLUMNS = COLUMNS | {
    "assetNumber": "asset", "vehicleManufacturerName": "make", "vehicleModelName": "model",
    "originalLoanAmount": "cap_cost", "obligorCreditScore": "credit_score",
    "paymentToIncomePercentage": "payment_to_income",
}


def load_new_leases(path: Path) -> pd.DataFrame:
    """Leases written since FIRST_ORIGINATION, one row per vehicle."""
    leases = pd.read_parquet(path, columns=list(VEHICLE_COLUMNS), filters=[
        ("originationDate", ">=", FIRST_ORIGINATION),
        ("vehicleManufacturerName", "in", list(MAKER_GROUPS)),
    ]).rename(columns=VEHICLE_COLUMNS).drop_duplicates(["make", "asset"])
    has_residuals = (leases["contract_residual"] > 0) & (leases["base_residual"] > 0)
    return leases[has_residuals & (leases["msrp"] > 0) & leases["model"].notna()]


def vehicle_table(leases: pd.DataFrame) -> pd.DataFrame:
    """Median MSRP, residuals and cap cost by make, model and term."""
    typical = pd.DataFrame({
        "make": leases["make"].str.strip().str.upper(),
        "model": leases["model"].str.strip().str.upper(),
        "term": leases["term"].astype(int),
        "msrp": leases["msrp"],
        "base_residual_pct": leases["base_residual"] / leases["msrp"],
        "contract_residual_pct": leases["contract_residual"] / leases["msrp"],
        "cap_cost_pct": leases["cap_cost"] / leases["msrp"],
    })
    grouped = typical[typical["term"].isin(TERMS)].groupby(["make", "model", "term"])
    table = grouped.median().round({"msrp": 0}).round(3).assign(leases=grouped.size())
    return table[table["leases"] >= MIN_LEASES].reset_index()


def customer_table(leases: pd.DataFrame, vehicles: pd.DataFrame) -> pd.DataFrame:
    """Average customers of each vehicle and term, by credit score band and then price band.

    Defaults come mostly from customers with a low score who financed a large share of MSRP, so a
    single average customer would understate them.
    """
    keys = ["make", "model", "term"]
    customers = pd.DataFrame({
        "make": leases["make"].str.strip().str.upper(),
        "model": leases["model"].str.strip().str.upper(),
        "term": leases["term"].astype(int),
        "credit_score": leases["credit_score"].where(leases["credit_score"].between(*CREDIT_SCORE_RANGE)),
        "price_to_msrp": (leases["cap_cost"] / leases["msrp"]).clip(0.4, 1.3),  # as in uvpm
        "payment_to_income": leases["payment_to_income"].where(leases["payment_to_income"].between(0, 1)),
    }).merge(vehicles[keys])
    customers = customers.dropna(subset=["credit_score", "price_to_msrp"])
    # Nissan stopped reporting payment-to-income; the few values left are not typical
    is_reported = customers.groupby(keys)["payment_to_income"].transform("count") * 2 > (
        customers.groupby(keys)["term"].transform("size"))
    customers["payment_to_income"] = customers["payment_to_income"].where(is_reported)
    customers["score_band"] = _band(customers.groupby(keys)["credit_score"], SCORE_BANDS)
    keys = [*keys, "score_band"]
    customers["price_band"] = _band(customers.groupby(keys)["price_to_msrp"], PRICE_BANDS)
    grouped = customers.groupby([*keys, "price_band"])
    table = grouped.agg(
        credit_score=("credit_score", "mean"), price_to_msrp=("price_to_msrp", "median"),
        payment_to_income=("payment_to_income", "median"), leases=("term", "size"))
    return table.round({"credit_score": 0, "price_to_msrp": 3, "payment_to_income": 3}).reset_index()


def _band(grouped: "pd.api.typing.SeriesGroupBy", count: int) -> pd.Series:
    """Equal-sized bands within each group, numbered from 1 at the lowest values."""
    return (grouped.rank(method="first", pct=True) * count).apply(np.ceil).astype(int)


def main() -> None:
    leases = load_new_leases(MASTER_PATH)
    table = vehicle_table(leases)
    table.to_csv(VEHICLES_PATH, index=False)
    customer_table(leases, table).to_csv(CUSTOMERS_PATH, index=False)
    print(table.groupby("term").agg(models=("model", "size"), leases=("leases", "sum")))
    print(f"\nSaved {VEHICLES_PATH} and {CUSTOMERS_PATH}")


if __name__ == "__main__":
    main()
