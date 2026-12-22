"""Build the return-rate table in lease_engine/presets.py from the lease ABS master dataset.

Run from the repo root: .venv/bin/python -m scripts.build_return_curve
See DECISIONS.md for the method and its limits.
"""
from pathlib import Path

import numpy as np
import pandas as pd

MASTER_PATH = Path("~/lease-abs-data/processed/master_dataset.parquet").expanduser()

# Left out: VW/Audi use the return code for buyouts too, Mercedes never uses it,
# and BMW has too few coded terminations.
MAKER_GROUPS = {
    "CHEVROLET": "GM", "GMC": "GM", "BUICK": "GM", "CADILLAC": "GM",
    "NISSAN": "Nissan", "INFINITI": "Nissan",
    "FORD": "Ford", "LINC": "Ford", "LINCOLN": "Ford",
    "TOYOTA": "Toyota",
}
BUYOUT_CODE, RETURN_CODE = "1", "2"  # terminationIndicator
MONTHS_EARLY = (-6, 3)               # ended at most 6 months after or 3 months before maturity
RESIDUAL_TO_MSRP = (0.20, 1.0)
SALE_PRICE_TO_MSRP = (0.15, 1.5)     # outside this range a sale price is treated as an error

VEHICLE_KEYS = ["make", "model", "lease_years"]
MARKET_KEYS = ["make", "quarter"]
FIT_ROUNDS = 30
SEVERITY_STEP, SEVERITY_LIMIT = 0.10, 0.30
TABLE_YEARS = (2023, 2026)           # recent behavior; earlier years had higher return rates
PERIODS = {"2017-20": (2017, 2020), "2021-22": (2021, 2022), "2023-26": (2023, 2026)}

COLUMNS = {
    "vehicleManufacturerName": "make", "vehicleModelName": "model",
    "vehicleValueAmount": "msrp", "contractResidualAmount": "contract_residual",
    "originalLoanTerm": "term",
    "originationDate": "start", "terminationDate": "end", "loanMaturityDate": "maturity",
    "terminationIndicator": "code", "totalLiquidationProceeds": "sale_price",
}


def load_leases(path: Path) -> pd.DataFrame:
    """Returns and buyouts near scheduled maturity, for makers with reliable return codes."""
    leases = pd.read_parquet(path, columns=list(COLUMNS), filters=[
        ("terminationIndicator", "in", [BUYOUT_CODE, RETURN_CODE]),
        ("vehicleManufacturerName", "in", list(MAKER_GROUPS)),
    ]).rename(columns=COLUMNS)
    leases["model"] = leases["model"].str.strip().str.upper()
    leases["group"] = leases["make"].map(MAKER_GROUPS)
    leases["is_returned"] = leases["code"] == RETURN_CODE
    leases["quarter"] = leases["end"].dt.to_period("Q").astype(str)
    leases["lease_years"] = (_months_between(leases["start"], leases["end"]) / 12).round().clip(1, 6)
    is_near_maturity = _months_between(leases["end"], leases["maturity"]).between(*MONTHS_EARLY)
    is_plausible = (leases["contract_residual"] / leases["msrp"]).between(*RESIDUAL_TO_MSRP)
    return leases[is_near_maturity & is_plausible & leases["model"].notna()].copy()


def _months_between(start: pd.Series, end: pd.Series) -> pd.Series:
    return (end.dt.year - start.dt.year) * 12 + end.dt.month - start.dt.month


def sold_cars(leases: pd.DataFrame) -> pd.DataFrame:
    """Returned cars with a plausible sale price."""
    price_to_msrp = leases["sale_price"] / leases["msrp"]
    return leases[leases["is_returned"] & price_to_msrp.between(*SALE_PRICE_TO_MSRP)]


def price_effects(
    sold: pd.DataFrame, market_keys: list[str],
) -> tuple[pd.Series, pd.Series, pd.Series]:
    """Split log(sale price / MSRP) into a vehicle effect, a market effect and what is left."""
    log_price = np.log(sold["sale_price"] / sold["msrp"])
    vehicle_groups = sold.groupby(VEHICLE_KEYS).ngroup()
    market_groups = sold.groupby(market_keys).ngroup()
    market = pd.Series(0.0, index=sold.index)
    for _ in range(FIT_ROUNDS):
        vehicle = (log_price - market).groupby(vehicle_groups).transform("mean")
        market = (log_price - vehicle).groupby(market_groups).transform("mean")
    return vehicle, market, log_price - vehicle - market


def add_market_value(leases: pd.DataFrame) -> pd.DataFrame:
    """Estimate every car's auction value the same way, whether it was returned or bought.

    log(sale price / MSRP) = vehicle effect (make, model, age) + market effect (make, quarter),
    fitted on returned cars. Cars whose model or quarter never sold are dropped.
    """
    sold = sold_cars(leases)
    vehicle, market, unexplained = price_effects(sold, MARKET_KEYS)
    noise_variance = unexplained.var()

    effects = sold.assign(vehicle_effect=vehicle, market_effect=market)
    leases = leases.join(effects.groupby(VEHICLE_KEYS)["vehicle_effect"].first(), on=VEHICLE_KEYS)
    leases = leases.join(effects.groupby(MARKET_KEYS)["market_effect"].first(), on=MARKET_KEYS)
    log_ratio = leases["vehicle_effect"] + leases["market_effect"] + noise_variance / 2
    leases["market_value"] = leases["msrp"] * np.exp(log_ratio)
    return leases.dropna(subset=["market_value"])


def return_table(leases: pd.DataFrame) -> pd.DataFrame:
    """Return rate by severity, to the nearest 10 points; the end rows hold everything beyond."""
    severity = leases["market_value"] / leases["contract_residual"] - 1
    nearest = (severity / SEVERITY_STEP).round() * SEVERITY_STEP
    nearest = (nearest.clip(-SEVERITY_LIMIT, SEVERITY_LIMIT) + 0.0).round(1)
    grouped = leases["is_returned"].groupby(nearest.rename("severity"))
    return grouped.agg(return_rate="mean", leases="size")


def main() -> None:
    leases = add_market_value(load_leases(MASTER_PATH))
    year = leases["end"].dt.year
    recent = leases[year.between(*TABLE_YEARS)]
    print(f"Table for {TABLE_YEARS[0]}-{TABLE_YEARS[1]}: {len(recent):,} leases, "
          f"{recent['is_returned'].mean():.1%} returned\n")
    print(return_table(recent).round(3).to_string(), "\n")

    splits = {name: leases[year.between(*years)] for name, years in PERIODS.items()}
    splits |= {"All years": leases} | dict(list(recent.groupby("group")))
    rates = {name: return_table(part)["return_rate"] for name, part in splits.items()}
    print(f"Return rate by period, and by maker for {TABLE_YEARS[0]}-{TABLE_YEARS[1]}")
    print(pd.DataFrame(rates).round(2).to_string())


if __name__ == "__main__":
    main()
