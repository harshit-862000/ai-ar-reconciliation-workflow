from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./ar_reconciliation.db")
    max_stage_retries: int = int(os.getenv("MAX_STAGE_RETRIES", "3"))
    stage_failure_probability: float = float(os.getenv("STAGE_FAILURE_PROBABILITY", "0.10"))
    workflow_random_seed: str | None = os.getenv("WORKFLOW_RANDOM_SEED") or None
    kaggle_dataset: str = os.getenv("KAGGLE_DATASET", "asiryi/ai-powered-erp-ar-reconciliation")


settings = Settings()

