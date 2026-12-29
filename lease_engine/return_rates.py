"""Return, default and total-loss rates for a deal, from the rr_model package."""
from dataclasses import replace
from functools import cache, lru_cache

import numpy as np
import pandas as pd
from rr_model.data import OUTCOMES, add_lease_features
from rr_model.model import ReturnRateModel

from lease_engine.deal import LeaseInputs
from lease_engine.forecast import DATA_FOLDER

CUSTOMERS_PATH = DATA_FOLDER / "customers.csv"
SEVERITIES = np.arange(-4, 5) / 10
HAZARD_SEVERITIES = np.append(np.arange(-10, 11) / 20, [0.7, 0.9])
SAMPLED_CUSTOMERS = 200   # for the average vehicle, which has thousands
CREDIT_SCORE_RANGE = (300.0, 900.0)
# Highest lifetime rate of any model and term with 1,000 leases: 48-month Chevrolet Cruze
MAX_DEFAULT_RATE = 0.137


@cache
def _model() -> ReturnRateModel:
    return ReturnRateModel.load()


@cache
def _load_customers() -> pd.DataFrame:
    table = pd.read_csv(CUSTOMERS_PATH)
    table["vehicle"] = (table["make"] + " " + table["model"]).str.replace("^LINC ", "LINCOLN ", regex=True)
    return table


def _customers(vehicle: str | None, term_months: int) -> pd.DataFrame:
    """Customers of this vehicle and term, or of every vehicle; empty if there are none."""
    table = _load_customers()
    is_vehicle = (vehicle is None) | (table["vehicle"] == vehicle)
    return table[(table["term"] == term_months) & is_vehicle]


def typical_credit_score(vehicle: str | None, term_months: int) -> float | None:
    """Average score on recent leases; None at terms the model does not cover."""
    customers = _customers(vehicle, term_months)
    if customers.empty:
        return None
    return float(round(np.average(customers["credit_score"], weights=customers["leases"])))


def with_model_rates(
    inputs: LeaseInputs, vehicle: str | None, credit_score: float, starting_deal: LeaseInputs,
) -> LeaseInputs:
    """This deal with rr_model's rates. `vehicle` None means the average of all vehicles.

    The starting selling price is a placeholder, so customers keep the amounts financed on recent
    leases, moved by how far this deal's net cap cost is from the starting deal's.
    """
    return replace(inputs, **_deal_rates(
        vehicle, inputs.term_months, inputs.msrp, inputs.base_residual, inputs.contract_residual,
        price_shift(inputs, starting_deal), credit_score))


def price_shift(inputs: LeaseInputs, starting_deal: LeaseInputs) -> float:
    """This deal's net cap cost less the starting deal's, as a share of MSRP."""
    return inputs.net_cap_cost / inputs.msrp - starting_deal.net_cap_cost / starting_deal.msrp


def monthly_chances(
    inputs: LeaseInputs, vehicle: str | None, credit_score: float, price_shift: float,
) -> dict[str, np.ndarray]:
    """Chance that an open lease ends each way, shape (months 1..term, HAZARD_SEVERITIES).

    Leases still open at maturity are settled then, though some really end up to six months later.
    """
    return _monthly_chances(
        vehicle, inputs.term_months, inputs.msrp, inputs.base_residual, inputs.contract_residual,
        price_shift, credit_score)


@lru_cache(maxsize=512)
def _monthly_chances(
    vehicle: str | None, term_months: int, msrp: float, base_residual: float,
    contract_residual: float, price_shift: float, credit_score: float,
) -> dict[str, np.ndarray]:
    model, start = _model(), _model().last_month + 1
    customers, leases = _deal_leases(
        vehicle, term_months, msrp, base_residual, contract_residual, price_shift, credit_score)
    if len(leases) > SAMPLED_CUSTOMERS:
        generator = np.random.default_rng(0)
        chosen = generator.choice(
            len(leases), SAMPLED_CUSTOMERS, p=customers["leases"] / customers["leases"].sum())
        leases, weights = leases.iloc[chosen], np.ones(SAMPLED_CUSTOMERS)
    else:
        weights = customers["leases"].to_numpy(float)
    leases = leases.reset_index(drop=True).assign(start_month=start, maturity=start + term_months)
    months = model.months(leases, start)
    months = months[months["to_maturity"].between(0, term_months - 1)]
    shape = (len(leases), term_months)

    # Risky customers leave early, so weight each month by who is still there
    base = model.hazards(months).sum(axis=1).to_numpy().reshape(shape)
    survived = np.cumprod(np.column_stack([np.ones(len(leases)), 1 - base[:, :-1]]), axis=1)
    weights = weights[:, None] * survived
    weights = weights / weights.sum(axis=0)

    chances = {name: np.empty((term_months, len(HAZARD_SEVERITIES))) for name in OUTCOMES}
    at_maturity = months["to_maturity"].to_numpy() == 0
    for column, severity in enumerate(HAZARD_SEVERITIES):
        rows = months.assign(severity=severity)
        hazards = model.hazards(rows)
        left = 1 - hazards.loc[at_maturity, ["default", "loss"]].sum(axis=1)
        share = model.return_share(rows[at_maturity])
        hazards.loc[at_maturity, "return"] = left * share
        hazards.loc[at_maturity, "payoff"] = left * (1 - share)
        for name in OUTCOMES:
            by_customer = hazards[name].to_numpy().reshape(shape)
            chances[name][:, column] = (by_customer * weights).sum(axis=0)
    return chances


@lru_cache(maxsize=512)
def _deal_rates(
    vehicle: str | None, term_months: int, msrp: float, base_residual: float,
    contract_residual: float, price_shift: float, credit_score: float,
) -> dict:
    """LeaseInputs fields averaged over customers whose scores average `credit_score`."""
    customers, leases = _deal_leases(
        vehicle, term_months, msrp, base_residual, contract_residual, price_shift, credit_score)
    rates = _model().new_lease_rates(leases, SEVERITIES)
    average = pd.Series(np.average(rates, axis=0, weights=customers["leases"]), index=rates.columns)
    return {
        "return_curve": tuple((float(s), float(average[s])) for s in SEVERITIES),
        "default_rate": min(float(average["default"]), MAX_DEFAULT_RATE),
        "total_loss_rate": float(average["loss"]),
    }


def _deal_leases(
    vehicle: str | None, term_months: int, msrp: float, base_residual: float,
    contract_residual: float, price_shift: float, credit_score: float,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The deal's customers, and this deal written for each of them."""
    customers = _customers(vehicle, term_months)
    score_shift = credit_score - typical_credit_score(vehicle, term_months)
    leases = add_lease_features(pd.DataFrame({
        "assetNumber": "deal",
        "vehicleManufacturerName": customers["make"], "vehicleModelName": customers["model"],
        "vehicleModelYear": np.nan,  # unknown, so uvpm uses its median
        "vehicleValueAmount": msrp, "originalLoanTerm": term_months,
        "originationDate": pd.Timestamp("2026-01-01"),  # not used: the lease starts after the data
        "baseResidualAmount": base_residual, "contractResidualAmount": contract_residual,
        "originalLoanAmount": (customers["price_to_msrp"] + price_shift) * msrp,
        "credit_score": (customers["credit_score"] + score_shift).clip(*CREDIT_SCORE_RANGE),
        "payment_to_income": customers["payment_to_income"],
    }))
    return customers, leases
