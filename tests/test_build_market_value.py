import numpy as np
import pandas as pd
import pytest

from lease_engine.presets import CONTRACT_RESIDUAL_PCT, preset_inputs
from scripts.build_market_value import recent_market_value, term_factors


def test_term_factors_ignore_differences_in_vehicle_mix():
    generator = np.random.default_rng(1)
    count = 20_000
    term = generator.choice([36, 48], count)
    # The model that holds its value is mostly leased for 48 months.
    is_strong = generator.random(count) < np.where(term == 48, 0.9, 0.1)
    retention = np.where(is_strong, 0.70, 0.45) * np.where(term == 48, 0.88, 1.0)
    leases = pd.DataFrame({
        "make": "M", "model": np.where(is_strong, "strong", "weak"), "quarter": "2024Q1",
        "term": term, "msrp": 40_000.0, "sale_price": 40_000.0 * retention, "is_returned": True,
    })
    raw = leases.groupby("term")["sale_price"].mean()
    assert raw[48] > raw[36]  # misleading without the adjustment
    assert term_factors(leases)[48] == pytest.approx(0.88, abs=0.001)


def test_recent_market_value_uses_one_term_and_the_latest_12_months():
    leases = pd.DataFrame({
        "end": pd.to_datetime(["2026-08-01", "2025-09-01", "2025-08-01", "2026-08-01"]),
        "term": [36, 36, 36, 24],
        "market_value": [50.0, 70.0, 10.0, 10.0], "msrp": 100.0,
    })
    assert recent_market_value(leases, 36) == pytest.approx(0.60)


def test_preset_market_value_falls_with_term_and_is_not_the_base_residual():
    presets = [preset_inputs(term) for term in CONTRACT_RESIDUAL_PCT]
    values = [inputs.starting_market_value_pct for inputs in presets]
    assert values == sorted(values, reverse=True)
    assert all(inputs.starting_market_value_pct != inputs.base_residual_pct for inputs in presets)
