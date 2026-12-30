"""Cached engine calls, so moving between screens does not recalculate."""
import numpy as np
import pandas as pd
import streamlit as st

from lease_engine import compare, forecast, profit, residual_loss
from lease_engine.deal import LeaseInputs
from lease_engine.scenarios import USED_VALUE_CHANGES, draw_scenarios


@st.cache_data(show_spinner=False, max_entries=50)
def program_result(inputs: LeaseInputs) -> profit.ProgramResult:
    return profit.simulate(inputs, draw_scenarios(inputs))


@st.cache_data(show_spinner=False, max_entries=50)
def lease_end_market_value(inputs: LeaseInputs) -> np.ndarray:
    return profit.lease_end_market_value(inputs, draw_scenarios(inputs))


@st.cache_data(show_spinner=False, max_entries=50)
def market_value_range(inputs: LeaseInputs, percentiles: list[float]) -> pd.DataFrame:
    return forecast.market_value_range(inputs, percentiles)


@st.cache_data(show_spinner=False, max_entries=50)
def severity_profile(inputs: LeaseInputs) -> pd.DataFrame:
    return profit.severity_profile(inputs, draw_scenarios(inputs))


@st.cache_data(show_spinner="Running each path month by month...", max_entries=50)
def monthly_residual(
    inputs: LeaseInputs, vehicle: str | None, credit_score: float, price_shift: float,
) -> residual_loss.MonthlyResult:
    return residual_loss.simulate_monthly(
        inputs, draw_scenarios(inputs), vehicle, credit_score, price_shift)


@st.cache_data(show_spinner=False, max_entries=50)
def stress_table(
    inputs: LeaseInputs, vehicle: str | None, credit_score: float, price_shift: float,
) -> pd.DataFrame:
    return residual_loss.stress_table(inputs, vehicle, credit_score, price_shift)


@st.cache_data(show_spinner=False, max_entries=50)
def used_value_curve(inputs: LeaseInputs) -> pd.DataFrame:
    return profit.used_value_curve(inputs)


@st.cache_data(show_spinner="Solving break-even points...", max_entries=50)
def break_evens(inputs: LeaseInputs) -> dict[str, float | None]:
    return {
        "apr": compare.break_even_apr(inputs),
        "base_residual": compare.break_even_base_residual(inputs),
        "used_value_change": compare.break_even_used_value_change(inputs),
    }


@st.cache_data(show_spinner=False, max_entries=50)
def offers(inputs: LeaseInputs, cash_equivalent: float) -> compare.OfferComparison:
    return compare.compare_offers(inputs, cash_equivalent)


@st.cache_data(show_spinner=False, max_entries=50)
def mix_curve(inputs: LeaseInputs, cash_equivalent: float) -> pd.DataFrame:
    return compare.mix_curve(inputs, cash_equivalent)


@st.cache_data(show_spinner="Finding the crossover...", max_entries=50)
def crossover_message(inputs: LeaseInputs, cash_equivalent: float) -> str:
    return compare.describe_crossover(inputs, cash_equivalent)


@st.cache_data(show_spinner=False, max_entries=50)
def advantage_curve(inputs: LeaseInputs, cash_equivalent: float) -> pd.DataFrame:
    advantages = [
        compare.residual_advantage(inputs, cash_equivalent, change) for change in USED_VALUE_CHANGES
    ]
    return pd.DataFrame({"change": USED_VALUE_CHANGES, "advantage": advantages})
