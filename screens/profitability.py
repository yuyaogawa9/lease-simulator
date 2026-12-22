"""Is this lease profitable, what drives it, and where does it break even?"""
import streamlit as st

from lease_engine.deal import monthly_payment
from lease_engine.profit import abs_balloon_cushion, abs_coverage
from ui import cached, charts
from ui.formatting import markdown_money, money

inputs = st.session_state["inputs"]
result = cached.program_result(inputs)
lender_profit = result.lender_profit.mean()

st.title("Profitability")
outcome = "earn" if lender_profit >= 0 else "lose"
st.markdown(
    f"The lender is expected to **{outcome} {markdown_money(abs(lender_profit))} per lease** after "
    "ABS funding cost and the return required on its own capital. All amounts are present values "
    "at signing.")

columns = st.columns(5)
columns[0].metric("Monthly payment", f"${monthly_payment(inputs):,.2f}")
columns[1].metric("Net profit", money(result.net_profit.mean()),
                  help="After ABS funding cost, before the capital charge.")
columns[2].metric("Lender profit", money(lender_profit),
                  help="Net profit less the return required on the part ABS does not fund.")
columns[3].metric("Chance of loss", f"{(result.lender_profit < 0).mean():.0%}",
                  help="Share of scenarios where lender profit is below zero.")
columns[4].metric("OEM incentive cost", money(result.oem_cost.mean()))

drivers = {name: values.mean() for name, values in result.drivers.items()}
st.plotly_chart(charts.profit_waterfall(drivers, result.capital_charge.mean()), width="stretch")

st.subheader("Break-even points")
st.caption("Each one changes a single input and holds the rest fixed.")
break_evens = cached.break_evens(inputs)


def show_break_even(column, label: str, value: float | None, current: float, help_text: str) -> None:
    if value is None:
        column.metric(label, "None in range", help=help_text)
        return
    column.metric(label, f"{value:.2%}", help=help_text)
    column.caption(f"Now {current:.2%}")


columns = st.columns(3)
show_break_even(columns[0], "APR", break_evens["apr"], inputs.apr,
                "APR at which expected lender profit is zero.")
show_break_even(columns[1], "Base residual (% MSRP)", break_evens["base_residual"],
                inputs.base_residual_pct,
                "Base residual at which expected lender profit is zero, with the same market value.")
show_break_even(columns[2], "Used values vs. expectation", break_evens["used_value_change"], 0.0,
                "Market-wide change in used values at which lender profit is zero.")

st.subheader("ABS coverage")
st.markdown(
    f"ABS debt matches the lease month by month. At maturity it is repaid from the vehicle: used "
    f"values can land **{abs_balloon_cushion(inputs):.0%}** below expectation before an average "
    "returned car no longer covers the ABS balloon.")
coverage = abs_coverage(inputs)
st.dataframe(
    coverage, hide_index=True, width="stretch", height=260,
    column_config={
        "month": "Month",
        "lease_cash_due": st.column_config.NumberColumn("Lease cash due", format="$%.2f"),
        "abs_interest": st.column_config.NumberColumn("ABS interest", format="$%.2f"),
        "abs_principal": st.column_config.NumberColumn("ABS principal", format="$%.2f"),
        "abs_balance": st.column_config.NumberColumn("ABS balance", format="$%.2f"),
        "coverage": st.column_config.NumberColumn("Coverage", format="%.2fx"),
    })
st.caption("Scheduled cash for a lease that runs to term. The last month is the contract residual.")
st.download_button("Download schedule (CSV)", coverage.to_csv(index=False), "abs_coverage.csv", "text/csv")
