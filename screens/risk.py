"""Where could used values land, how bad can it get, and what drives the bad cases?"""
import numpy as np
import streamlit as st

from lease_engine.forecast import load_history
from lease_engine.profit import MAX_RETURN_GAIN, worst_5pct_average
from lease_engine.residual_loss import STRESS_MONTHS
from lease_engine.vehicles import load_vehicles, value_by_month
from ui import cached, charts
from ui.formatting import markdown_money, money

inputs = st.session_state["inputs"]
result = cached.program_result(inputs)
expected = result.lender_profit.mean()
worst = worst_5pct_average(result.lender_profit)

st.title("Risk")
st.subheader("Market value vs. contract residual")
market_value = cached.lease_end_market_value(inputs)
is_below = market_value < inputs.contract_residual
shortfall = (inputs.contract_residual - market_value[is_below]).mean() if is_below.any() else 0.0
low, middle, high = np.quantile(market_value, [0.05, 0.50, 0.95]) / inputs.msrp
contract_residual_pct = inputs.contract_residual / inputs.msrp
start_month = load_history().index[-1]
vehicle = st.session_state["vehicle"]
if inputs.value_path is None:
    history = load_history()
    start = f"actual auction prices for the three months to {start_month:%B %Y}"
    path = "The forecast follows the usual yearly price cycle: high in spring, low in December. "
else:
    history = value_by_month(vehicle, inputs.term_months)[:start_month]
    start = f"this vehicle's estimated value in {start_month:%B %Y}"
    if vehicle is None:
        path = ("Past values are each maker's auction price level, averaged over recent leases. The "
                "forecast gradually returns to each maker's average level and follows the yearly "
                "price cycle. ")
    elif load_vehicles().loc[(vehicle, inputs.term_months), "warning"] == "ev":
        path = ("Past values are the auction price level of all electric vehicles, applied to this "
                "one. The forecast stays at today's level and follows the yearly price cycle. ")
    else:
        path = ("Past values are the maker's auction price level, applied to this vehicle. The "
                "forecast gradually returns to the maker's average level and follows the yearly "
                "price cycle. ")
    if vehicle is None:
        path += "The range replays each maker's own past price moves, weighted by leases. "
    elif load_vehicles().loc[(vehicle, inputs.term_months), "warning"] == "ev":
        path += ("The range replays the average maker's past price moves, without a return to "
                 "average: electric vehicle prices have mostly fallen, so they say little about "
                 "risk. ")
    else:
        path += "The range replays the maker's own past price moves. "
st.markdown(
    f"The average car is worth less than its contract residual at lease end in "
    f"**{is_below.mean():.0%} of simulations**. The forecast starts from {start}.")
columns = st.columns(4)
columns[0].metric("Chance below contract", f"{is_below.mean():.0%}")
columns[1].metric("Average shortfall when below", money(shortfall),
                  help="Contract residual less market value per car, before returns and OEM support.")
columns[2].metric("Middle outcome (% MSRP)", f"{middle:.1%}",
                  help=f"Contract residual: {contract_residual_pct:.1%}.")
columns[3].metric("90% range (% MSRP)", f"{low:.0%} to {high:.0%}")

value_range = cached.market_value_range(inputs, [0.05, 0.25, 0.50, 0.75, 0.95]) / inputs.msrp
left, right = st.columns(2)
left.plotly_chart(
    charts.market_value_forecast(
        history * inputs.starting_market_value_pct, value_range, contract_residual_pct),
    width="stretch")
right.plotly_chart(
    charts.market_value_histogram(market_value / inputs.msrp, contract_residual_pct),
    width="stretch")
st.caption("Both charts show the average car. Individual cars vary around it, and the profit "
           f"figures include that. {path}The simulation can only repeat kinds of moves seen since "
           f"{'2017' if inputs.market_groups is None else 'October 2018'}.")

st.subheader("Lender profit")
st.markdown(
    f"In the worst 5% of scenarios the lender averages **{markdown_money(worst)} per lease**, "
    f"against {markdown_money(expected)} expected. Scenarios vary used values and defaults across "
    "the whole program, so these losses do not average out with more leases.")

columns = st.columns(4)
columns[0].metric("Expected lender profit", money(expected))
columns[1].metric("Worst 5% average", money(worst))
columns[2].metric("Chance of loss", f"{(result.lender_profit < 0).mean():.0%}")
columns[3].metric("Average return rate", f"{result.return_rate.mean():.0%}",
                  help="Among leases that reach maturity.")

left, right = st.columns(2)
left.plotly_chart(charts.profit_histogram(result.lender_profit, expected, worst), width="stretch")
curve = cached.used_value_curve(inputs)
right.plotly_chart(
    charts.used_value_line(curve, "lender_profit", "Lender profit when used values move",
                           "Lender profit per lease"),
    width="stretch")

st.subheader("Returns by severity")
st.caption("Severity is market value compared with contract residual at lease end. "
           "Results are before any OEM support. Negative is a loss; a returned car worth more "
           f"than its residual earns a gain, capped at {MAX_RETURN_GAIN:.0%} of the residual.")
profile = cached.severity_profile(inputs)
left, right = st.columns(2)
left.plotly_chart(
    charts.severity_bars(profile, "return_rate", "Return rate", ".0%"), width="stretch")
right.plotly_chart(
    charts.severity_bars(profile, "result_per_lease", "Contribution to residual result ($ per lease)", "$,.0f"),
    width="stretch")
st.dataframe(
    profile.assign(share_of_leases=profile["share_of_leases"] * 100,
                   return_rate=profile["return_rate"] * 100),
    hide_index=True, width="stretch",
    column_config={
        "severity": "Market vs. contract",
        "share_of_leases": st.column_config.NumberColumn("Share of leases", format="%.1f%%"),
        "return_rate": st.column_config.NumberColumn("Return rate", format="%.1f%%"),
        "result_per_returned_car": st.column_config.NumberColumn(
            "Gain or loss per returned car ($)", format="%,.0f"),
        "result_per_lease": st.column_config.NumberColumn("Gain or loss per lease ($)", format="%,.0f"),
    })

st.subheader("Residual loss by month")
if st.session_state["rate_model_inputs"] is None:
    st.caption("Not available at 60 months or with your own rates: it needs rr_model's monthly chances.")
else:
    monthly = cached.monthly_residual(inputs, *st.session_state["rate_model_inputs"])
    st.caption("The sections above settle every return and buyout at maturity. This one lets rr_model "
               "end leases in any month of each scenario, so cars bought out early never reach a "
               "residual loss. Before any OEM support, per lease signed, not discounted. Negative is "
               "a loss. A customer who returns early is assumed to pay the remaining payments.")
    columns = st.columns(4)
    columns[0].metric("Expected residual result", money(monthly.residual_result.mean()))
    columns[1].metric("Worst 5% average", money(worst_5pct_average(monthly.residual_result)))
    columns[2].metric("Returned", f"{monthly.returned.sum():.0%}",
                      help=f"{monthly.returned[:-1].sum():.0%} before maturity.")
    columns[3].metric("Bought out", f"{monthly.bought.sum():.0%}",
                      help=f"{monthly.bought[:-1].sum():.0%} before maturity.")
    left, right = st.columns(2)
    left.plotly_chart(charts.endings_by_month(monthly.returned, monthly.bought), width="stretch")
    stress = cached.stress_table(inputs, *st.session_state["rate_model_inputs"])
    right.markdown("**Stress test: used values fall below the forecast**")
    right.dataframe(
        stress.assign(drop=stress["drop"] * 100, returned=stress["returned"] * 100),
        hide_index=True, width="stretch",
        column_config={
            "drop": st.column_config.NumberColumn("Fall", format="%.0f%%"),
            "returned": st.column_config.NumberColumn("Returned", format="%.0f%%"),
            "result_per_returned_car": st.column_config.NumberColumn(
                "Per returned car ($)", format="%,.0f"),
            "result_per_lease": st.column_config.NumberColumn("Per lease ($)", format="%,.0f"),
        })
    right.caption(f"The fall builds evenly over the first {STRESS_MONTHS} months and does not recover. "
                  "It is a what-if with no probability attached.")
