"""Pydantic contracts for the k8s_analyzer service."""
from typing import Literal

from pydantic import BaseModel, Field


class K8sAnalyzerHealthResponse(BaseModel):
    status: str = "ok"
    service: str = "k8s_analyzer"
    enabled: bool


class K8sScanRequest(BaseModel):
    namespaces: list[str] = Field(default_factory=list)
    tail_lines: int = Field(default=200, ge=1, le=2000)
    dry_run: bool = True


class Finding(BaseModel):
    namespace: str
    pod: str
    container: str
    reason: str
    anomaly_type: str
    root_cause: str
    suggested_fix: str
    severity: Literal["P1", "P2", "P3", "P4"]
    confidence: float
    restart_count: int = 0
    log_excerpt: str = ""


class K8sScanResponse(BaseModel):
    status: Literal["completed"]
    scanned_pods: int
    findings: list[Finding] = Field(default_factory=list)
    notified: bool = False
    errors: list[str] = Field(default_factory=list)
