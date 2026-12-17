import pytest
from fastapi.testclient import TestClient

from robotready.api.app import create_app
from robotready.core.energy import EnergyScenario, estimate


@pytest.mark.parametrize("rate,high,status", [
    (60, None, "nominal_only"), (60, 60, "within_range"),
    (59, 61, "sensitive"), (60.00001, 65, "exceeds"),
])
def test_reserve_limits_before_display_rounding(rate, high, status):
    scenario = EnergyScenario(start_pct=80, reserve_pct=20, high_wh_per_km=high)
    result = estimate(1000, rate, 100, scenario)
    assert result.status == status
    assert result.usable_wh == 60
    assert result.nominal_margin_wh == pytest.approx(60-rate)
    if high is not None:
        assert result.high_margin_wh == pytest.approx(60-high)


def test_missing_energy_and_zero_budget():
    scenario = EnergyScenario(start_pct=25, reserve_pct=25)
    assert estimate(200, None, 10, None) is None
    assert estimate(200, 10, 10, None).status == "unknown"
    assert estimate(200, 10, None, scenario).usable_wh is None
    assert estimate(200, 10, 10, scenario).status == "exceeds"


def test_api_energy_validation_and_profile_capacity():
    with TestClient(create_app()) as client:
        path = "/v1/routes/alternatives"
        profile = next(p for p in client.get("/v1/profiles").json()["profiles"] if p["id"] == "narrow_robot_v1")
        p = dict(profile, id="battery_fixture", battery_wh=10)
        assert client.post("/v1/profiles", json=p).status_code == 201
        base = dict(profile_id=p["id"], start_node="N_HUB", end_node="N_DEST_A")
        original = client.post(path, json=base).json()
        scenario = dict(start_pct=80, reserve_pct=20, high_wh_per_km=15)
        payload = dict(base, wh_per_km=10, energy_scenario=scenario)
        response = client.post(path, json=payload).json()
        assert original["pareto_front_ranks"] == response["pareto_front_ranks"]
        candidate = response["candidates"][0]
        assert candidate["estimated_wh"] == 4.54
        assert candidate["energy"]["status"] == "sensitive"
        assert candidate["energy"]["high_margin_wh"] == pytest.approx(-.81)
        for invalid in (dict(scenario, start_pct=101), dict(scenario, reserve_pct=85),
                        dict(scenario, high_wh_per_km=8), dict(start_pct=10)):
            assert client.post(path, json=dict(payload, energy_scenario=invalid)).status_code == 422
        assert client.post(path, json=dict(base, energy_scenario=scenario)).status_code == 422
