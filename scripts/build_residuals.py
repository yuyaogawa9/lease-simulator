"""Build the starting residuals in lease_engine/presets.py from the lease ABS master dataset.

Run from the repo root: .venv/bin/python -m scripts.build_residuals
See DECISIONS.md for the method and its limits.
"""
from pathlib import Path

import pandas as pd

from scripts.build_market_value import TERMS
from scripts.build_return_curve import MAKER_GROUPS, MASTER_PATH

FIRST_ORIGINATION = pd.Timestamp("2025-01-01")
COLUMNS = {
    "originalLoanTerm": "term", "vehicleValueAmount": "msrp",
    "contractResidualAmount": "contract_residual", "baseResidualAmount": "base_residual",
}


def load_new_leases(path: Path) -> pd.DataFrame:
    """Leases written since FIRST_ORIGINATION, whether or not they have ended."""
    leases = pd.read_parquet(path, columns=list(COLUMNS), filters=[
        ("originationDate", ">=", FIRST_ORIGINATION),
        ("vehicleManufacturerName", "in", list(MAKER_GROUPS)),
    ]).rename(columns=COLUMNS)
    has_residuals = (leases["contract_residual"] > 0) & (leases["base_residual"] > 0)
    return leases[has_residuals & (leases["msrp"] > 0)]


def residual_table(leases: pd.DataFrame) -> pd.DataFrame:
    """Median contract and base residual as a share of MSRP, by term."""
    shares = pd.DataFrame({
        "term": leases["term"],
        "contract": leases["contract_residual"] / leases["msrp"],
        "base": leases["base_residual"] / leases["msrp"],
    })
    grouped = shares[shares["term"].isin(TERMS)].groupby("term")
    return grouped.median().assign(leases=grouped.size())


def main() -> None:
    leases = load_new_leases(MASTER_PATH)
    print(f"Leases written since {FIRST_ORIGINATION:%Y-%m}\n")
    print(residual_table(leases).round(3).to_string())


if __name__ == "__main__":
    main()
