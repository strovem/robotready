"""User-supplied consumption and reserve scenarios. No inferred battery defaults."""
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class EnergyScenario(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    start_pct: float = Field(ge=0, le=100)
    reserve_pct: float = Field(ge=0, le=100)
    high_wh_per_km: float | None = Field(default=None, gt=0, le=1e6)

    @model_validator(mode="after")
    def reserve_available(self):
        if self.reserve_pct > self.start_pct:
            raise ValueError("Reserve exceeds initial charge")
        return self


class EnergyEstimate(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    status: Literal["unknown", "nominal_only", "within_range", "sensitive", "exceeds"]
    battery_wh: float | None
    wh_per_km: float
    scenario: EnergyScenario | None
    usable_wh: float | None = None
    nominal_wh: float
    high_wh: float | None = None
    nominal_margin_wh: float | None = None
    high_margin_wh: float | None = None


def estimate(length_m: float, rate: float | None, battery_wh: float | None,
             scenario: EnergyScenario | None) -> EnergyEstimate | None:
    if rate is None:
        if scenario is not None:
            raise ValueError("Battery scenario requires Wh/km")
        return None
    if not 0 < rate <= 1e6:
        raise ValueError("Invalid energy consumption")
    distance = Decimal(str(length_m)) / 1000
    nominal = distance * Decimal(str(rate))
    high = None
    if scenario and scenario.high_wh_per_km is not None:
        if scenario.high_wh_per_km < rate:
            raise ValueError("High consumption is below nominal")
        high = distance * Decimal(str(scenario.high_wh_per_km))
    result = dict(battery_wh=battery_wh, wh_per_km=rate, scenario=scenario,
                  nominal_wh=float(nominal), high_wh=None if high is None else float(high))
    if battery_wh is None or scenario is None:
        return EnergyEstimate(status="unknown", **result)
    usable = Decimal(str(battery_wh)) * (
        Decimal(str(scenario.start_pct)) - Decimal(str(scenario.reserve_pct))) / 100
    if nominal > usable:
        status = "exceeds"
    elif high is None:
        status = "nominal_only"
    elif high > usable:
        status = "sensitive"
    else:
        status = "within_range"
    return EnergyEstimate(status=status, usable_wh=float(usable),
                          nominal_margin_wh=float(usable-nominal),
                          high_margin_wh=None if high is None else float(usable-high), **result)
