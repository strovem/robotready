"""Hypothetical demo robot profiles for RobotReady (M0 Foundation).

All parameters here are explicitly hypothetical demonstration profiles based on
DATA_CONTRACT.md v0.1 and do NOT represent verified manufacturer specifications
or real operational safety limits.
"""

from __future__ import annotations

from robotready.models import ProfileSourceType, RobotProfile

NARROW_ROBOT_PROFILE = RobotProfile(
    id="narrow_robot_v1",
    name="Narrow Sidewalk Courier (Hypothetical Demo)",
    description=(
        "Hypothetical compact wheeled delivery profile for M0/M1 evaluation. "
        "Demo parameters only; not a verified manufacturer specification."
    ),
    mobility="wheeled",
    width_m=0.55,
    clearance_margin_m=0.10,
    max_abs_slope_pct=8.0,
    max_step_m=0.03,
    require_network=False,
    minimum_network_rating=None,
    minimum_surface_rating=40.0,
    incompatible_surfaces=["stairs", "sand", "mud", "unpaved_boulders"],
    source_type=ProfileSourceType.HYPOTHETICAL,
    provenance="DATA_CONTRACT.md v0.1 example narrow hypothetical profile (demo only)",
    profile_version="0.1.0",
)

WIDER_ROBOT_PROFILE = RobotProfile(
    id="wider_robot_v1",
    name="Wider Cargo Robot (Hypothetical Demo)",
    description=(
        "Hypothetical wider wheeled service/cargo profile requiring wider sidewalks, "
        "gentler slopes, lower step height, and minimum modelled network connectivity. "
        "Demo parameters only; not a verified manufacturer specification."
    ),
    mobility="wheeled",
    width_m=0.80,
    clearance_margin_m=0.15,
    max_abs_slope_pct=5.0,
    max_step_m=0.02,
    require_network=True,
    minimum_network_rating=60.0,
    minimum_surface_rating=50.0,
    incompatible_surfaces=["stairs", "sand", "mud", "gravel", "unpaved_boulders"],
    source_type=ProfileSourceType.HYPOTHETICAL,
    provenance="DATA_CONTRACT.md v0.1 example wider hypothetical profile (demo only)",
    profile_version="0.1.0",
)

HYPOTHETICAL_PROFILES: dict[str, RobotProfile] = {
    NARROW_ROBOT_PROFILE.id: NARROW_ROBOT_PROFILE,
    WIDER_ROBOT_PROFILE.id: WIDER_ROBOT_PROFILE,
}


def get_default_profiles() -> list[RobotProfile]:
    """Return copies of the default hypothetical robot profiles."""
    return [profile.model_copy(deep=True) for profile in HYPOTHETICAL_PROFILES.values()]


def get_profile_by_id(profile_id: str) -> RobotProfile:
    """Look up a hypothetical robot profile by ID or raise KeyError."""
    if profile_id not in HYPOTHETICAL_PROFILES:
        available = ", ".join(sorted(HYPOTHETICAL_PROFILES))
        raise KeyError(
            f"Unknown robot profile '{profile_id}'. Available profiles: {available}"
        )
    return HYPOTHETICAL_PROFILES[profile_id].model_copy(deep=True)
