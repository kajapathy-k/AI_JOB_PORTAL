"""Router for k8s_analyzer endpoints, proxied through the gateway at /k8s/*."""
from fastapi import APIRouter, Depends

from common.config import K8S_ANALYZER_ENABLED
from common.security import require_recruiter

from ..schemas import K8sAnalyzerHealthResponse, K8sScanRequest, K8sScanResponse
from ..service import K8sAnalyzerService

router = APIRouter(prefix="/k8s", tags=["k8s-analyzer"])
service = K8sAnalyzerService()


@router.get("/health", response_model=K8sAnalyzerHealthResponse)
def health():
    return K8sAnalyzerHealthResponse(enabled=K8S_ANALYZER_ENABLED)


@router.post("/scan", response_model=K8sScanResponse)
def scan(
    body: K8sScanRequest,
    recruiter=Depends(require_recruiter),
):
    return service.scan(body, recruiter)
