"""Thin wrapper around the official Kubernetes Python client.

Loads credentials with in-cluster config when running as a pod in EKS, and
falls back to the developer's kubeconfig for local dev (works against EKS via
`aws eks update-kubeconfig`). All functions are read-only — list pods, read
logs, list events — matching the least-privilege RBAC the agent ships with.
"""
from __future__ import annotations

from typing import Any

from common.config import K8S_LOG_TAIL_LINES, K8S_RESTART_THRESHOLD

# Reasons we treat as anomalies. CrashLoopBackOff / ImagePull* surface in the
# container `waiting` state; OOMKilled in the `terminated` state.
WAITING_ANOMALIES = {"CrashLoopBackOff", "ImagePullBackOff", "ErrImagePull", "CreateContainerConfigError"}
TERMINATED_ANOMALIES = {"OOMKilled", "Error", "ContainerCannotRun"}


class K8sUnavailable(RuntimeError):
    """Raised when the Kubernetes client or cluster config cannot be loaded."""


def _core_api():
    """Build a CoreV1Api, loading in-cluster config first then kubeconfig.

    Imported lazily so the service can boot (and serve /health) even when the
    `kubernetes` package or a cluster context is missing.
    """
    try:
        from kubernetes import client, config
        from kubernetes.config.config_exception import ConfigException
    except ImportError as exc:  # pragma: no cover - dependency missing
        raise K8sUnavailable(
            "The 'kubernetes' package is not installed. Run: pip install kubernetes"
        ) from exc

    try:
        config.load_incluster_config()
    except ConfigException:
        try:
            config.load_kube_config()
        except Exception as exc:  # noqa: BLE001 - surface any kubeconfig error
            raise K8sUnavailable(
                f"Could not load Kubernetes config (in-cluster or kubeconfig): {exc}"
            ) from exc
    return client.CoreV1Api()


def list_pods(namespaces: list[str] | None = None) -> list[Any]:
    """Return V1Pod objects for the given namespaces (all namespaces if empty)."""
    api = _core_api()
    if namespaces:
        pods: list[Any] = []
        for ns in namespaces:
            pods.extend(api.list_namespaced_pod(namespace=ns).items)
        return pods
    return api.list_pod_for_all_namespaces().items


def detect_anomalies(pods: list[Any]) -> list[dict[str, Any]]:
    """Flag unhealthy pods from container status alone (no LLM, cheap).

    Returns one record per unhealthy container with the reason and the pod
    coordinates needed to fetch logs.
    """
    anomalies: list[dict[str, Any]] = []
    for pod in pods:
        meta = pod.metadata
        statuses = (pod.status.container_statuses or []) if pod.status else []
        for cs in statuses:
            reason = None
            detail = ""
            state = cs.state
            if state and state.waiting and state.waiting.reason in WAITING_ANOMALIES:
                reason = state.waiting.reason
                detail = state.waiting.message or ""
            elif state and state.terminated and state.terminated.reason in TERMINATED_ANOMALIES:
                reason = state.terminated.reason
                detail = state.terminated.message or ""
            elif (cs.restart_count or 0) >= K8S_RESTART_THRESHOLD:
                reason = "HighRestartCount"
                detail = f"restartCount={cs.restart_count}"

            if reason:
                anomalies.append(
                    {
                        "namespace": meta.namespace,
                        "pod": meta.name,
                        "container": cs.name,
                        "reason": reason,
                        "detail": detail,
                        "restart_count": cs.restart_count or 0,
                    }
                )
    return anomalies


def fetch_logs(namespace: str, pod: str, container: str, tail_lines: int | None = None) -> str:
    """Return the recent log tail for a container, preferring the crashed instance."""
    api = _core_api()
    tail = tail_lines or K8S_LOG_TAIL_LINES
    # `previous=True` grabs the logs of the last terminated container, which is
    # what we want for CrashLoopBackOff / OOMKilled. Fall back to current logs.
    for previous in (True, False):
        try:
            return api.read_namespaced_pod_log(
                name=pod,
                namespace=namespace,
                container=container,
                tail_lines=tail,
                previous=previous,
            )
        except Exception:  # noqa: BLE001 - no previous container, try current
            continue
    return ""


def recent_events(namespace: str, pod: str, limit: int = 10) -> list[str]:
    """Return recent event messages for a pod (probe failures, scheduling, etc.)."""
    api = _core_api()
    try:
        events = api.list_namespaced_event(
            namespace=namespace,
            field_selector=f"involvedObject.name={pod}",
        ).items
    except Exception:  # noqa: BLE001
        return []
    messages = [
        f"[{e.type}] {e.reason}: {e.message}".strip()
        for e in events
        if e.message
    ]
    return messages[-limit:]
