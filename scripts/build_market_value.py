"""Market value by lease term, used by scripts/build_forecast.py. See DECISIONS.md for the method."""
import numpy as np
import pandas as pd

from scripts.build_return_curve import sold_cars

TERMS = [24, 36, 39, 48, 60]
BASE_TERM = 36       # by far the most common, so it sets the level
RECENT_MONTHS = 12
FIT_ROUNDS = 200


def recent_market_value(leases: pd.DataFrame, term: int) -> float:
    """Average market value / MSRP for leases of one term that ended in the latest 12 months."""
    first_month = leases["end"].max() - pd.DateOffset(months=RECENT_MONTHS - 1)
    recent = leases[(leases["end"] >= first_month) & (leases["term"] == term)]
    return float((recent["market_value"] / recent["msrp"]).mean())


def term_factors(leases: pd.DataFrame) -> pd.Series:
    """Sale price / MSRP at each term relative to 36 months, for the same model and market.

    Comparing raw averages would mislead, because each term has a different mix of vehicles.
    """
    sold = sold_cars(leases[leases["term"].isin(TERMS)])
    log_price = np.log(sold["sale_price"] / sold["msrp"])
    vehicle_groups = sold.groupby(["make", "model"]).ngroup()
    market_groups = sold.groupby(["make", "quarter"]).ngroup()
    market = pd.Series(0.0, index=sold.index)
    term = pd.Series(0.0, index=sold.index)
    for _ in range(FIT_ROUNDS):
        vehicle = (log_price - market - term).groupby(vehicle_groups).transform("mean")
        market = (log_price - vehicle - term).groupby(market_groups).transform("mean")
        term = (log_price - vehicle - market).groupby(sold["term"]).transform("mean")
    effects = term.groupby(sold["term"]).first()
    return np.exp(effects - effects[BASE_TERM])
