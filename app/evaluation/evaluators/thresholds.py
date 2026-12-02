from pydantic import BaseModel, Field


class ThresholdConfig(BaseModel):
    minimum_score: float = Field(
        ge=0.0,
        le=1.0,
    )