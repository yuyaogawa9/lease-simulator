"""Runs each screen headlessly to catch errors and check displayed values against the engine."""
import pytest
from streamlit.testing.v1 import AppTest

from lease_engine.compare import compare_offers
from lease_engine.deal import monthly_payment
from lease_engine.presets import CONTRACT_RESIDUAL_PCT, preset_inputs
from lease_engine.profit import lease_end_market_value, simulate
from lease_engine.scenarios import draw_scenarios
from ui.formatting import markdown_money, money
from ui.sidebar import GROUPS

SCREENS = ["screens/profitability.py", "screens/risk.py", "screens/cash_vs_residual.py"]


def open_screen(path: str, term: int = 36) -> AppTest:
    app = AppTest.from_file("../app.py", default_timeout=60).run()
    app.selectbox(key="term").set_value(term)
    return app.switch_page(path).run()


def metric(app: AppTest, label: str) -> str:
    return next(item.value for item in app.metric if item.label == label)


@pytest.mark.parametrize("path", SCREENS)
@pytest.mark.parametrize("term", list(CONTRACT_RESIDUAL_PCT))
def test_screen_runs_for_every_term(path, term):
    app = open_screen(path, term)
    assert not app.exception
    assert not app.error


def test_profitability_shows_engine_values():
    inputs = preset_inputs(36)
    result = simulate(inputs, draw_scenarios(inputs))
    app = open_screen(SCREENS[0])
    assert metric(app, "Monthly payment") == f"${monthly_payment(inputs):,.2f}"
    assert metric(app, "Lender profit") == money(result.lender_profit.mean())


def test_risk_shows_the_chance_of_ending_below_contract():
    inputs = preset_inputs(36)
    market_value = lease_end_market_value(inputs, draw_scenarios(inputs))
    app = open_screen(SCREENS[1])
    chance = (market_value < inputs.contract_residual).mean()
    assert metric(app, "Chance below contract") == f"{chance:.0%}"


def test_comparison_shows_engine_values():
    offers = compare_offers(preset_inputs(36), 2_000.0)
    app = open_screen(SCREENS[2])
    gap = offers.residual_result.combined_profit.mean() - offers.cash_result.combined_profit.mean()
    assert any(markdown_money(abs(gap)) in item.value for item in app.markdown)


@pytest.mark.parametrize("name, step", [
    (name, step) for rows in GROUPS.values() for name, _, _, step in rows
    if name != "used_value_default_correlation"
])
def test_every_sidebar_entry_changes_the_result(name, step):
    app = AppTest.from_file("../app.py", default_timeout=60).run()
    before = app.session_state["inputs"]
    entry = app.number_input(key=f"{name}_36")
    entry.set_value(entry.value + step)
    app.run()
    after = app.session_state["inputs"]
    assert not app.exception and not app.error
    assert getattr(after, name) > getattr(before, name)


def test_zero_incentive_says_there_is_nothing_to_compare():
    app = open_screen(SCREENS[2])
    app.number_input[-1].set_value(0.0) if app.number_input[-1].label.startswith("Incentive") else (
        next(item for item in app.number_input if item.label.startswith("Incentive")).set_value(0.0))
    app.run()
    assert not app.exception
    assert any("Both offers are identical" in item.value for item in app.markdown)


def test_invalid_entry_shows_an_error_not_a_crash():
    app = AppTest.from_file("../app.py", default_timeout=60).run()
    app.number_input(key="down_payment_36").set_value(30_000.0)
    app.run()
    assert not app.exception
    assert "net cap cost" in app.error[0].value
