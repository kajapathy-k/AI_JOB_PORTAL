"""Service layer for executing the k8s_analyzer graph."""
from uuid import uuid4

from common.config import K8S_DEFAULT_NAMESPACES

from .analyzer_graph import run_analyzer
from .schemas import Finding, K8sScanRequest, K8sScanResponse


class K8sAnalyzerService:
    def scan(self, request: K8sScanRequest, actor: dict) -> K8sScanResponse:
        namespaces = request.namespaces or K8S_DEFAULT_NAMESPACES
        final_state = run_analyzer(
            {
                "run_id": str(uuid4()),
                "requester_id": actor["user_id"],
                "namespaces": namespaces,
                "tail_lines": request.tail_lines,
                "dry_run": request.dry_run,
                "errors": [],
            }
        )
        findings = [Finding(**f) for f in final_state.get("findings", [])]
        return K8sScanResponse(
            status="completed",
            scanned_pods=final_state.get("scanned_pods", 0),
            findings=findings,
            notified=final_state.get("notified", False),
            errors=final_state.get("errors", []),
        )
