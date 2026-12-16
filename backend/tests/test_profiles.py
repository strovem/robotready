"""Tests for hypothetical robot profiles and profile validation rules."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from robotready.core.profiles import (
    NARROW_ROBOT_PROFILE,
    WIDER_ROBOT_PROFILE,
    get_default_profiles,
    get_profile_by_id,
)
from robotready.models import ProfileSourceType, RobotProfile


def test_default_hypothetical_profiles_match_data_contract() -> None:
    profiles = get_default_profiles()
    assert len(profiles) == 2

    narrow = get_profile_by_id("narrow_robot_v1")
    assert narrow == NARROW_ROBOT_PROFILE
    assert narrow.source_type == ProfileSourceType.HYPOTHETICAL
    assert narrow.width_m == 0.55
    assert narrow.clearance_margin_m == 0.10
    assert narrow.required_clear_width_m == 0.75
    assert narrow.max_abs_slope_pct == 8.0
    assert narrow.max_step_m == 0.03
    assert narrow.require_network is False
    assert narrow.minimum_network_rating is None

    wider = get_profile_by_id("wider_robot_v1")
    assert wider == WIDER_ROBOT_PROFILE
    assert wider.source_type == ProfileSourceType.HYPOTHETICAL
    assert wider.width_m == 0.80
    assert wider.clearance_margin_m == 0.15
    assert wider.required_clear_width_m == 1.10
    assert wider.max_abs_slope_pct == 5.0
    assert wider.max_step_m == 0.02
    assert wider.require_network is True
    assert wider.minimum_network_rating == 60.0


def test_profile_lookup_and_copy_isolation() -> None:
    copy_profile = get_profile_by_id("narrow_robot_v1")
    copy_profile.width_m = 0.99
    assert NARROW_ROBOT_PROFILE.width_m == 0.55

    with pytest.raises(KeyError, match="Unknown robot profile"):
        get_profile_by_id("nonexistent_robot")


def test_reject_invalid_robot_profile_parameters() -> None:
    with pytest.raises(ValidationError, match="minimum_network_rating"):
        RobotProfile(
            id="bad_net_profile",
            name="Missing Min Network Rating",
            width_m=0.60,
            clearance_margin_m=0.10,
            max_abs_slope_pct=6.0,
            max_step_m=0.02,
            require_network=True,
            minimum_network_rating=None,
            source_type=ProfileSourceType.HYPOTHETICAL,
            provenance="Unit test",
        )

    with pytest.raises(ValidationError):
        RobotProfile(
            id="bad_width_profile",
            name="Zero Width",
            width_m=0.0,
            clearance_margin_m=0.10,
            max_abs_slope_pct=6.0,
            max_step_m=0.02,
            require_network=False,
            source_type=ProfileSourceType.HYPOTHETICAL,
            provenance="Unit test",
        )

    with pytest.raises(ValidationError):
        RobotProfile(
            id="bad_slope_profile",
            name="Negative Slope",
            width_m=0.60,
            clearance_margin_m=0.10,
            max_abs_slope_pct=-1.0,
            max_step_m=0.02,
            require_network=False,
            source_type=ProfileSourceType.HYPOTHETICAL,
            provenance="Unit test",
        )
