"""Sidebar form that turns user entries into validated LeaseInputs."""
import pandas as pd
import streamlit as st

from lease_engine.deal import LEASE_END, UPFRONT, LeaseInputs
from lease_engine.presets import (
    CONTRACT_RESIDUAL_PCT, SOURCES, VEHICLE_SOURCES, Source, preset_inputs, vehicle_inputs,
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
        ("default_rate", "Lifetime default rate (%)", PERCENT, 0.25),
        ("repo_haircut", "Repo sale discount (%)", PERCENT, 1.0),
        ("repo_cost", "Repo cost ($)", DOLLAR, 50.0),
        ("deficiency_recovery", "Deficiency recovered (%)", PERCENT, 5.0),
        ("total_loss_rate", "Lifetime total-loss rate (%)", PERCENT, 0.25),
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
        if vehicle == AVERAGE_VEHICLE:
            preset, sources, key = preset_inputs(term), SOURCES, str(term)
        else:
            preset, sources = vehicle_inputs(vehicle, term), SOURCES | VEHICLE_SOURCES
            key = f"{term}_{vehicle}"
            warning = load_vehicles().loc[(vehicle, term), "warning"]
            if warning:
                st.warning(VEHICLE_WARNINGS[warning])
        entries: dict[str, object] = {"term_months": term}
        for group, input_rows in GROUPS.items():
            with st.expander(group, expanded=group in ("Deal", "Residual", "Incentives")):
                for name, label, kind, step in input_rows:
                    entries[name] = _number_entry(
                        name, label, kind, step, preset, sources[name], key)
                if group == "Incentives":
                    entries["support_settlement"] = _settlement_entry(preset, key)
        with st.expander("Return behavior"):
            entries["return_curve"] = _return_curve_entry(preset, sources["return_curve"], key)
    try:
        return LeaseInputs(**entries)
    except ValueError as error:
        st.error(f"Check the sidebar entries. {error}".replace("$", "\\$"))
        st.stop()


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


def _return_curve_entry(
    preset: LeaseInputs, source: Source, key: str,
) -> tuple[tuple[float, float], ...]:
    severity_column, rate_column = "Market vs. contract (%)", "Return rate (%)"
    st.caption(source.note)
    table = pd.DataFrame(preset.return_curve, columns=[severity_column, rate_column]) * 100
    edited = st.data_editor(
        table.round(1), num_rows="dynamic", hide_index=True,
        column_config={  # short labels so both columns fit in the sidebar
            severity_column: st.column_config.NumberColumn(
                "Severity", width=80, format="%.1f%%",
                help="Market value compared with contract residual at lease end."),
            rate_column: st.column_config.NumberColumn(
                "Returned", width=80, format="%.1f%%",
                help="Share of customers who return the car."),
        },
        key=f"return_curve_{key}")
    complete_rows = edited.dropna().sort_values(severity_column) / 100
    return tuple(complete_rows.itertuples(index=False, name=None))
