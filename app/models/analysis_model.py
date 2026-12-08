from datetime import datetime, timezone
from pydantic import BaseModel, Field


class DiseaseResult(BaseModel):
    name: str
    confidence: float = Field(ge=0, le=1)
    description: str


class TreatmentResult(BaseModel):
    treatment_name: str
    treatment_type: str
    instructions: str
    urgency: str


class AnalysisAssessment(BaseModel):
    title: str
    crop_detected: str
    severity: str
    diseases: list[DiseaseResult]
    treatments: list[TreatmentResult]
    overall_health: str
    additional_notes: str


class AnalysisResult(AnalysisAssessment):
    analysis_id: str
    user_id: str
    image_id: str
    batch_id: str | None = None
    analysis_date: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )