from dataclasses import replace

import numpy as np
import pytest

from lease_engine.deal import monthly_payment
from lease_engine.schedule import build_schedule


def test_lease_balance_starts_at_net_cap_cost_less_first_payment(example):
    schedule = build_schedule(example)
    assert schedule.lease_balance[0] + monthly_payment(example) == pytest.approx(example.net_cap_cost)


def test_lease_balance_ends_at_contract_residual(example):
    schedule = build_schedule(replace(example, residual_subvention=2_000.0))
    assert schedule.lease_balance[-1] == pytest.approx(0.488 * 40_150 + 2_000)


def test_abs_debt_service_is_advance_rate_times_payment(example):
    schedule = build_schedule(example)
    debt = schedule.abs_debt
    service = debt[:-1] * (1 + example.abs_rate / 12) - debt[1:]
    np.testing.assert_allclose(service[:-1], 0.85 * monthly_payment(example))


def test_abs_debt_at_maturity_is_sized_on_base_not_contract_residual(example):
    schedule = build_schedule(replace(example, residual_subvention=2_000.0))
    assert schedule.abs_debt[-1] == pytest.approx(0.85 * 0.488 * 40_150)
