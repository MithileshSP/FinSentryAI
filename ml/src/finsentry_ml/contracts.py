from pydantic import BaseModel
from typing import List


class RiskReason(BaseModel):

    indicator: str

    description: str


class RiskResult(BaseModel):

    risk_level: str

    risk_score: int

    classification: str

    reasons: List[RiskReason]

    is_confirmed_fraud: bool = False