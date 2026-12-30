"""Sidebar form that turns user entries into validated LeaseInputs."""
import pandas as pd
import streamlit as st

from lease_engine.deal import LEASE_END, UPFRONT, LeaseInputs
from lease_engine.presets import (
    CONTRACT_RESIDUAL_PCT, SOURCES, VEHICLE_SOURCES, Source, preset_inputs, vehicle_inputs,
)
from lease_engine.return_rates import (
    CREDIT_SCORE_RANGE, MAX_DEFAULT_RATE, price_shift, typical_credit_score, with_model_rates,
)
from lease_engine.vehicles import load_vehicles, vehicle_names

AVERAGE_VEHICLE = "Average vehicle"
VEHICLE_WARNINGS = {
    "ev": "Electric vehicle: prices have kept falling, so past uvpm forecasts were too high. "
          "Consider a lower market value or a negative trend.",
    "no_sales": "No auction sales of this model yet. Its market value is based on an average "
                "model of the same make.",
}
SETTLEMENT_LABELS = {LEASE_END: "At lease end", UPFRONT: "Upfront"}

# (field, label, step); percent fields are shown as 6.0 and stored as 0.06
DOLLAR, PERCENT, NUMBER = "dollar", "percent", "number"
GROUPS = {
    "Deal": [
        ("msrp", "MSRP ($)", DOLLAR, 500.0),
        ("selling_price", "Selling price ($)", DOLLAR, 500.0),
        ("acquisition_fee", "Acquisition fee ($)", DOLLAR, 50.0),
        ("down_payment", "Down payment ($)", DOLLAR, 250.0),
        ("apr", "APR (%)", PERCENT, 0.25),
    ],
    "Residual": [
        ("base_residual_pct", "Base residual (% MSRP)", PERCENT, 1.0),
        ("starting_market_value_pct", "Market value today (% MSRP)", PERCENT, 1.0),
        ("market_trend", "Used-value trend (% per year)", PERCENT, 1.0),
    ],
    "Incentives": [
        ("cash_rebate", "Cash rebate ($)", DOLLAR, 250.0),
        ("residual_subvention", "Residual subvention ($)", DOLLAR, 250.0),
        ("oem_share_below_base", "OEM share of loss below base (%)", PERCENT, 5.0),
    ],
    "ABS funding": [
        ("abs_rate", "All-in ABS rate (%)", PERCENT, 0.25),
        ("advance_rate", "Advance rate (%)", PERCENT, 1.0),
        ("required_return", "Required return on lender capital (%)", PERCENT, 0.5),
    ],
    "Credit and insurance": [
        ("repo_haircut", "Repo sale discount (%)", PERCENT, 1.0),
        ("repo_cost", "Repo cost ($)", DOLLAR, 50.0),
        ("deficiency_recovery", "Deficiency recovered (%)", PERCENT, 5.0),
        ("insurance_deductible", "Insurance deductible ($)", DOLLAR, 100.0),
        ("gap_recovery", "Gap recovered (%)", PERCENT, 5.0),
        ("first_day_depreciation", "First-day depreciation (%)", PERCENT, 1.0),
    ],
    "Uncertainty": [
        ("forecast_width", "Used-value forecast width (%)", PERCENT, 10.0),
        ("vehicle_volatility", "Car-to-car volatility (%)", PERCENT, 1.0),
        ("default_volatility", "Default-rate volatility (%)", PERCENT, 5.0),
        ("used_value_default_correlation", "Used-value/default correlation", NUMBER, 0.1),
    ],
    "Costs": [
        ("monthly_servicing_cost", "Servicing ($ per month)", DOLLAR, 1.0),
        ("auction_cost", "Auction cost ($)", DOLLAR, 50.0),
        ("disposition_fee", "Disposition fee ($)", DOLLAR, 50.0),
    ],
}

RATES = [
    ("default_rate", "Lifetime default rate (%)", PERCENT, 0.25),
    ("total_loss_rate", "Lifetime total-loss rate (%)", PERCENT, 0.25),
]
SEVERITY_COLUMN, RATE_COLUMN = "Market vs. contract (%)", "Return rate (%)"


def read_inputs() -> LeaseInputs:
    """Render the sidebar and return its inputs; stops the page if an entry is invalid."""
    with st.sidebar:
        term = st.selectbox(
            "Lease term (loads starting values)", list(CONTRACT_RESIDUAL_PCT), index=1,
            format_func=lambda months: f"{months} months", key="term",
            help="Changing the term resets every entry below to that term's starting values.")
        st.caption("\\* Placeholder. Replace it with your own assumption.")
        vehicle = st.selectbox(
            "Vehicle (loads starting values)", [AVERAGE_VEHICLE, *vehicle_names(term)],
            key=f"vehicle_{term}",
            help="Loads the MSRP, residuals and market value of this model. Changing it resets "
                 "every entry below. Models with at least 100 recent leases of this term are "
                 "listed; there are none at 60 months.")
        if preset_inputs(term).value_path is None:
            st.warning(f"{term}-month leases are not model-based: there are too few recent ones. "
                       "Values and rates are older averages.")
        if vehicle == AVERAGE_VEHICLE:
            preset, sources, key = preset_inputs(term), SOURCES, str(term)
        else:
            preset, sources = vehicle_inputs(vehicle, term), SOURCES | VEHICLE_SOURCES
            key = f"{term}_{vehicle}"
            warning = load_vehicles().loc[(vehicle, term), "warning"]
            if warning:
                st.warning(VEHICLE_WARNINGS[warning])
        st.session_state["vehicle"] = None if vehicle == AVERAGE_VEHICLE else vehicle
        entries: dict[str, object] = {
            "term_months": term, "value_path": preset.value_path, "value_by_age": preset.value_by_age,
            "market_groups": preset.market_groups}
        for group, input_rows in GROUPS.items():
            with st.expander(group, expanded=group in ("Deal", "Residual", "Incentives")):
                for name, label, kind, step in input_rows:
                    entries[name] = _number_entry(
                        name, label, kind, step, preset, sources[name], key)
                if group == "Incentives":
                    entries["support_settlement"] = _settlement_entry(preset, key)
        with st.expander("Returns, defaults and total losses", expanded=True):
            return _with_rates(entries, preset, st.session_state["vehicle"], key)


def _with_rates(
    entries: dict[str, object], preset: LeaseInputs, vehicle: str | None, key: str,
) -> LeaseInputs:
    """The deal with rates from rr_model, or from the user."""
    typical_score = typical_credit_score(vehicle, preset.term_months)
    is_modeled = typical_score is not None
    if is_modeled:
        credit_score = st.number_input(
            "Average credit score", *CREDIT_SCORE_RANGE, value=float(typical_score), step=10.0,
            format="%.0f", key=f"credit_score_{key}",
            help="Average across the program. Individual scores are spread around it as on recent "
                 "leases of this vehicle and term.")
        is_modeled = not st.checkbox(
            "Enter my own rates", key=f"own_rates_{key}",
            help="Off: rr_model updates the rates below whenever the deal changes. On: they stay "
                 "as you enter them.")
    rates = {name: getattr(preset, name) for name, *_ in RATES} | {"return_curve": preset.return_curve}
    if not is_modeled:
        for name, label, kind, step in RATES:
            rates[name] = _number_entry(name, label, kind, step, preset, SOURCES[name], key)
        rates["return_curve"] = _return_curve_entry(preset, key)
    inputs = _validated(entries | rates)
    if is_modeled:
        st.session_state["rate_model_inputs"] = (vehicle, credit_score, price_shift(inputs, preset))
        inputs = with_model_rates(inputs, vehicle, credit_score, preset)
        _show_rates(inputs)
    else:
        st.session_state["rate_model_inputs"] = None
    return inputs


def _validated(entries: dict[str, object]) -> LeaseInputs:
    try:
        return LeaseInputs(**entries)
    except ValueError as error:
        st.error(f"Check the sidebar entries. {error}".replace("$", "\\$"))
        st.stop()


def _show_rates(inputs: LeaseInputs) -> None:
    st.markdown(f"Lifetime default rate: **{inputs.default_rate:.2%}**  \n"
                f"Lifetime total-loss rate: **{inputs.total_loss_rate:.2%}**")
    if inputs.default_rate == MAX_DEFAULT_RATE:
        st.caption(f"The model's default rate was higher. It is capped at {MAX_DEFAULT_RATE:.1%}, the "
                   "highest seen for any model and term.")
    table = pd.DataFrame(inputs.return_curve, columns=[SEVERITY_COLUMN, RATE_COLUMN]) * 100
    st.dataframe(table, hide_index=True, column_config=_rate_columns())
    st.caption("From rr_model, for a lease of this deal written now. It assumes customers' behavior "
               "gradually returns to its 2017-2026 average. See DECISIONS.md.")


def _rate_columns() -> dict:
    """Short labels so both columns fit in the sidebar."""
    return {
        SEVERITY_COLUMN: st.column_config.NumberColumn(
            "Severity", width=80, format="%.1f%%",
            help="Market value compared with contract residual at lease end."),
        RATE_COLUMN: st.column_config.NumberColumn(
            "Returned", width=80, format="%.1f%%",
            help="Share of customers who return the car."),
    }


def _label(source: Source, label: str) -> str:
    return f"{label} \\*" if source.is_placeholder else label


def _number_entry(
    name: str, label: str, kind: str, step: float, preset: LeaseInputs, source: Source, key: str,
) -> float:
    scale = 100.0 if kind == PERCENT else 1.0
    entry = st.number_input(
        _label(source, label), value=round(getattr(preset, name) * scale, 4), step=step,
        format="%.0f" if kind == DOLLAR else "%.2f",
        help=source.note, key=f"{name}_{key}")
    return entry / scale


def _settlement_entry(preset: LeaseInputs, key: str) -> str:
    return st.radio(
        _label(SOURCES["support_settlement"], "Residual support is paid"), list(SETTLEMENT_LABELS),
        format_func=SETTLEMENT_LABELS.get, help=SOURCES["support_settlement"].note,
        key=f"support_settlement_{key}")


def _return_curve_entry(preset: LeaseInputs, key: str) -> tuple[tuple[float, float], ...]:
    st.caption(SOURCES["return_curve"].note)
    table = pd.DataFrame(preset.return_curve, columns=[SEVERITY_COLUMN, RATE_COLUMN]) * 100
    edited = st.data_editor(
        table.round(1), num_rows="dynamic", hide_index=True, column_config=_rate_columns(),
        key=f"return_curve_{key}")
    complete_rows = edited.dropna().sort_values(SEVERITY_COLUMN) / 100
    return tuple(complete_rows.itertuples(index=False, name=None))
