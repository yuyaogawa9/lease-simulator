"""Lease profitability and risk simulator. Run with: streamlit run app.py"""
import streamlit as st

from ui.sidebar import read_inputs

st.set_page_config(page_title="Lease profitability and risk", layout="wide")

page = st.navigation([
    st.Page("screens/profitability.py", title="Profitability", default=True),
    st.Page("screens/risk.py", title="Risk"),
    st.Page("screens/cash_vs_residual.py", title="Cash vs. residual"),
], position="top")

st.session_state["inputs"] = read_inputs()
page.run()
