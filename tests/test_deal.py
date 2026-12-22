from dataclasses import replace

import pytest

from lease_engine.deal import equal_payment_subvention, monthly_payment


def test_payment_uses_money_factor_formula(example):
    # depreciation 17,101.80/36 = 475.05; rent charge 56,288.20 x 0.0025 = 140.72
    assert monthly_payment(example) == pytest.approx(615.77, abs=0.005)


def test_equal_payment_subvention_matches_the_cash_payment(example):
    subvention = equal_payment_subvention(2_000.0, example)
    cash_offer = replace(example, cash_rebate=2_000.0)
    residual_offer = replace(example, residual_subvention=subvention)

    assert subvention == pytest.approx(2_395.60, abs=0.01)
    assert monthly_payment(cash_offer) == pytest.approx(555.21, abs=0.005)
    assert monthly_payment(residual_offer) == pytest.approx(monthly_payment(cash_offer))


@pytest.mark.parametrize("field, bad_value", [
    ("msrp", 0.0), ("term_months", 0), ("apr", -0.01), ("base_residual_pct", 1.2),
    ("advance_rate", 1.1), ("default_rate", -0.1), ("forecast_width", -0.1), ("market_trend", -1.0),
    ("used_value_default_correlation", 1.5), ("cash_rebate", -1.0),
    ("support_settlement", "monthly"),
])
def test_invalid_input_error_names_the_field_and_value(example, field, bad_value):
    with pytest.raises(ValueError, match=field) as error:
        replace(example, **{field: bad_value})
    assert str(bad_value) in str(error.value)


def test_return_curve_must_have_increasing_severity(example):
    with pytest.raises(ValueError, match="return_curve"):
        replace(example, return_curve=((0.0, 0.5), (-0.1, 0.7)))


def test_return_curve_rates_must_be_probabilities(example):
    with pytest.raises(ValueError, match="return_curve"):
        replace(example, return_curve=((-0.1, 1.4), (0.0, 0.5)))


def test_residual_above_net_cap_cost_is_rejected(example):
    with pytest.raises(ValueError, match="payment"):
        replace(example, down_payment=30_000.0)


def test_apr_too_high_for_term_is_rejected(example):
    with pytest.raises(ValueError, match="apr"):
        replace(example, apr=0.70)
