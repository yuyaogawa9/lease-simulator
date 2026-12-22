"""Is an incentive dollar better spent as cash or as residual support?"""
import numpy as np
import pandas as pd
import streamlit as st

from lease_engine.deal import monthly_payment
from lease_engine.profit import ProgramResult, worst_5pct_average
from ui import cached, charts
from ui.formatting import markdown_money, money

inputs = st.session_state["inputs"]

st.title("Cash vs. residual")
cash_equivalent = st.number_input(
    "Incentive, as cash ($)", min_value=0.0, value=2_000.0, step=250.0, format="%.0f",
    help="Replaces the rebate and subvention in the sidebar on this screen only. The residual "
         "offer is sized to give the same monthly payment.")
try:
    offers = cached.offers(inputs, cash_equivalent)
except ValueError as error:
    st.error(f"This incentive is too large for the deal. {error}".replace("$", "\\$"))
    st.stop()


def party_values(result: ProgramResult, summarize) -> dict[str, float]:
    return {
        "Lender": summarize(result.lender_profit),
        "OEM": summarize(-result.oem_cost),
        "Combined": summarize(result.combined_profit),
    }


def offer_table(summarize) -> pd.DataFrame:
    return pd.DataFrame({
        "Cash": party_values(offers.cash_result, summarize),
        "Residual support": party_values(offers.residual_result, summarize),
    })


expected = offer_table(np.mean)
worst = offer_table(worst_5pct_average)
st.markdown(f"**{cached.crossover_message(inputs, cash_equivalent)}**")
if cash_equivalent > 0:
    gap = expected.loc["Combined", "Residual support"] - expected.loc["Combined", "Cash"]
    tail_gap = worst.loc["Combined", "Residual support"] - worst.loc["Combined", "Cash"]
    st.markdown(
        f"Averaged over all scenarios, residual support is {markdown_money(abs(gap))} per lease "
        f"{'better' if gap >= 0 else 'worse'} than cash for the lender and OEM combined, and "
        f"{markdown_money(abs(tail_gap))} {'better' if tail_gap >= 0 else 'worse'} in the worst 5%. "
        f"It wins in {offers.residual_win_rate:.0%} of scenarios.")

columns = st.columns(5)
columns[0].metric("Payment, both offers", f"${monthly_payment(offers.cash_inputs):,.2f}")
columns[1].metric("Cash rebate", money(offers.cash_inputs.cash_rebate))
columns[2].metric("Equivalent subvention", money(offers.residual_inputs.residual_subvention))
columns[3].metric("Buyout price, cash", money(offers.cash_inputs.contract_residual))
columns[4].metric("Buyout price, residual", money(offers.residual_inputs.contract_residual),
                  help="Residual support makes it more expensive for the customer to buy the car.")

left, right = st.columns(2)
left.plotly_chart(charts.offer_bars(expected, "Expected result ($ per lease)"), width="stretch")
right.plotly_chart(charts.offer_bars(worst, "Average of each party's worst 5% ($ per lease)"),
                   width="stretch")
st.caption(
    "Combined is lender profit less OEM incentive cost. It leaves out the OEM's margin on the "
    "vehicle, so use it to compare offers, not to judge whether the OEM makes money. Worst cases "
    "do not add up across parties because each has its own worst scenarios.")

left, right = st.columns(2)
left.plotly_chart(
    charts.used_value_line(
        cached.advantage_curve(inputs, cash_equivalent), "advantage",
        "Gain from residual support instead of cash", "Combined, $ per lease"),
    width="stretch")
mix = cached.mix_curve(inputs, cash_equivalent)
right.plotly_chart(charts.mix_line(mix), width="stretch")

with st.expander("Results for each mix"):
    st.dataframe(
        mix.assign(cash_share=mix["cash_share"] * 100), hide_index=True, width="stretch",
        column_config={
            "cash_share": st.column_config.NumberColumn("Cash share", format="%.0f%%"),
            **{name: st.column_config.NumberColumn(name.replace("_", " ").capitalize(), format="$%.0f")
               for name in mix.columns if name != "cash_share"},
        })
