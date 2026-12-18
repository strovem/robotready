"""Camera metadata in true degrees and WGS84."""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Pose(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    crs: Literal["EPSG:4326"] = "EPSG:4326"
    lon: float | None = Field(None, ge=-180, le=180)
    lat: float | None = Field(None, ge=-90, le=90)
    accuracy_m: float | None = Field(None, ge=0)
    heading: float | None = Field(None, ge=0, lt=360)
    pitch: float | None = Field(None, ge=-90, le=90)
    side: Literal["left", "right"] | None = None
    captured: datetime | None = None

    @model_validator(mode="after")
    def validate_pair(self):
        if (self.lon is None) != (self.lat is None):
            raise ValueError("Both coordinates required")
        if self.captured and self.captured.tzinfo is None:
            raise ValueError("Use ISO timestamps with offset")
        return self
