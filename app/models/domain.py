from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime

class Document(BaseModel):
    filename: str
    content: str
    metadata: Dict[str, Any] = Field(default_factory=dict)

class Evidence(BaseModel):
    chunk_text: str
    confidence_score: float = 0.0
    metadata: Dict[str, Any] = Field(default_factory=dict)

class Control(BaseModel):
    id: str
    name: str
    description: str
    theme: Optional[str] = None
    framework: Optional[str] = None
    overlap: Optional[str] = None

class Framework(BaseModel):
    name: str
    controls: List[Control]

class Finding(BaseModel):
    control_id: str
    verdict: str
    reasoning: str
    quoted_evidence: Optional[str] = None
    confidence: float = 0.0

class ComplianceResult(BaseModel):
    control_id: str
    control_name: str
    theme: str
    framework: str
    verdict: str
    confidence: float
    quoted_evidence: Optional[str] = None
    reasoning: str

    def to_dict(self):
        return self.model_dump()

class Risk(BaseModel):
    id: str
    description: str
    severity: str
    related_controls: List[str] = Field(default_factory=list)

class Recommendation(BaseModel):
    id: str
    description: str
    priority: str
    related_controls: List[str] = Field(default_factory=list)

class AnalysisReport(BaseModel):
    frameworks: List[str]
    results: Dict[str, List[ComplianceResult]]
    llm_provider_used: str
    retrieval_method_used: str
    chunks_indexed: int
    top_k: int
    document_relevance_warning: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    metrics: Dict[str, Any] = Field(default_factory=dict)

class RunHistory(BaseModel):
    id: int
    filename: str
    frameworks: str
    llm_provider: str
    retrieval_method: str
    response: Dict[str, Any]
    user_id: Optional[int] = None
    timestamp: str
