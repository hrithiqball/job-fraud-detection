"""Cloudflare Python Worker: FastAPI in front of the exported models."""

from pathlib import Path
from typing import Literal

from fastapi import FastAPI
from pydantic import BaseModel, Field
from workers import asgi

import jobfraud
from jobfraud.model import FraudModel

# Loaded at import time, so it is part of the deploy-time snapshot, not each request.
MODEL = FraudModel((Path(jobfraud.__file__).parent / "model.bin").read_bytes())

app = FastAPI(title="Fraudulent Job Posting System")


class JobPosting(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    description: str = Field(min_length=1, max_length=30_000)
    company_profile: str = Field("", max_length=30_000)
    requirements: str = Field("", max_length=30_000)
    benefits: str = Field("", max_length=30_000)
    employment_type: str = Field("", max_length=100)
    required_experience: str = Field("", max_length=100)
    required_education: str = Field("", max_length=100)
    function: str = Field("", max_length=100)
    industry: str = Field("", max_length=200)
    salary_range: str = Field("", max_length=100)
    # Required on purpose: a silent default would shift the fraud score.
    telecommuting: bool
    has_company_logo: bool
    has_questions: bool


class Prediction(BaseModel):
    fraud_probability: float
    risk_category: Literal["low", "medium", "high"]
    is_fraudulent: bool
    model_used: Literal["nb", "rf"]
    raises_risk: list[str]
    lowers_risk: list[str]


@app.get("/api/health")
async def health():
    return {"status": "ok"}


@app.get("/api/metrics")
async def metrics():
    return MODEL.info


@app.post("/api/predict")
async def predict(job: JobPosting, model: Literal["nb", "rf"] = "rf") -> Prediction:
    return Prediction(**MODEL.predict(job.model_dump(), model))


Default = asgi.entrypoint(app)
