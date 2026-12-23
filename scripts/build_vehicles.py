"""Build data/vehicles.csv, the typical recent lease of each model, for the vehicle picker.

Run from the repo root: .venv/bin/python -m scripts.build_vehicles
See DECISIONS.md for the method and its limits.
"""
from pathlib import Path

import pandas as pd

from lease_engine.vehicles import VEHICLES_PATH
from scripts.build_market_value import TERMS
from scripts.build_residuals import COLUMNS, FIRST_ORIGINATION
from scripts.build_return_curve import MAKER_GROUPS, MASTER_PATH

MIN_LEASES = 100
VEHICLE_COLUMNS = COLUMNS | {
    "assetNumber": "asset", "vehicleManufacturerName": "make", "vehicleModelName": "model",
    "originalLoanAmount": "cap_cost",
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


def main() -> None:
    table = vehicle_table(load_new_leases(MASTER_PATH))
    table.to_csv(VEHICLES_PATH, index=False)
    print(table.groupby("term").agg(models=("model", "size"), leases=("leases", "sum")))
    print(f"\nSaved {VEHICLES_PATH}")


if __name__ == "__main__":
    main()
