"""Runs each screen headlessly to catch errors and check displayed values against the engine."""
import numpy as np
import pytest
from streamlit.testing.v1 import AppTest

from lease_engine.compare import compare_offers
from lease_engine.deal import monthly_payment
from lease_engine.presets import (
    CONTRACT_RESIDUAL_PCT, VEHICLE_SOURCES, preset_inputs, vehicle_inputs,
)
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


def pick_vehicle(vehicle: str) -> AppTest:
    app = AppTest.from_file("../app.py", default_timeout=60).run()
    return app.selectbox(key="vehicle_36").set_value(vehicle).run()


def test_picking_a_vehicle_loads_its_values_and_changing_term_works():
    app = pick_vehicle("NISSAN ROGUE AWD")
    assert not app.exception and not app.error and not app.sidebar.warning
    shown, expected = app.session_state["inputs"], vehicle_inputs("NISSAN ROGUE AWD", 36)
    for name in VEHICLE_SOURCES:
        np.testing.assert_allclose(getattr(shown, name), getattr(expected, name), rtol=1e-3, atol=1e-3)
    app.selectbox(key="term").set_value(60).run()
    assert not app.exception and not app.error
    assert app.session_state["inputs"].msrp == preset_inputs(60).msrp


def test_electric_vehicle_shows_a_warning():
    app = pick_vehicle("FORD MACH E")
    assert "Electric vehicle" in app.sidebar.warning[0].value


def test_rates_follow_the_credit_score():
    app = AppTest.from_file("../app.py", default_timeout=60).run()
    before = app.session_state["inputs"].default_rate
    score = app.number_input(key="credit_score_36")
    score.set_value(score.value - 60).run()
    assert not app.exception and not app.error
    assert app.session_state["inputs"].default_rate > before


def test_capped_default_rate_is_explained():
    app = AppTest.from_file("../app.py", default_timeout=60).run()
    assert not any("capped at" in item.value for item in app.caption)
    app.selectbox(key="term").set_value(48).run()
    app.selectbox(key="vehicle_48").set_value("CHEVROLET EQUINOX - EV").run()
    assert not app.exception and not app.error
    assert any("capped at 13.7%" in item.value for item in app.caption)


def test_own_rates_stay_when_the_deal_changes():
    app = AppTest.from_file("../app.py", default_timeout=60).run()
    app.checkbox(key="own_rates_36").check().run()
    app.number_input(key="default_rate_36").set_value(5.0)
    app.number_input(key="msrp_36").set_value(45_000.0).run()
    assert not app.exception and not app.error
    assert app.session_state["inputs"].default_rate == pytest.approx(0.05)


@pytest.mark.parametrize("vehicle, text", [
    ("TOYOTA CAMRY", "returns to the maker's average"), ("FORD MACH E", "all electric vehicles"),
])
def test_risk_explains_the_vehicles_forecast(vehicle, text):
    app = pick_vehicle(vehicle).switch_page(SCREENS[1]).run()
    assert not app.exception and not app.error
    assert any(text in item.value for item in app.caption)
    assert app.session_state["inputs"].value_path == vehicle_inputs(vehicle, 36).value_path


@pytest.mark.parametrize("term", list(CONTRACT_RESIDUAL_PCT))
def test_only_60_months_is_marked_as_not_model_based(term):
    app = open_screen(SCREENS[1], term)
    warned = any("not model-based" in item.value for item in app.warning)
    assert warned == (term == 60)
