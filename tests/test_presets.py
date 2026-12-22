from dataclasses import fields

import pytest

from lease_engine.deal import LeaseInputs
from lease_engine.presets import CONTRACT_RESIDUAL_PCT, SOURCES, preset_inputs


@pytest.mark.parametrize("term, contract_pct", [(24, 0.700), (36, 0.616), (39, 0.610), (48, 0.520), (60, 0.374)])
def test_preset_contract_residual_matches_recent_leases(term, contract_pct):
    inputs = preset_inputs(term)
    assert inputs.term_months == term
    assert inputs.contract_residual / inputs.msrp == pytest.approx(contract_pct)


def test_every_input_has_a_source_note():
    input_names = {field.name for field in fields(LeaseInputs)}
    assert set(SOURCES) == input_names


def test_unknown_term_is_rejected():
    with pytest.raises(ValueError, match="30"):
        preset_inputs(30)


def test_terms_are_in_order():
    assert list(CONTRACT_RESIDUAL_PCT) == [24, 36, 39, 48, 60]
