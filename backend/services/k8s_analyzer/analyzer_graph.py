"""Groq-powered LangGraph workflow for the k8s_analyzer service.

Linear pipeline mirroring devops_agent's StateGraph:
  collect_pods -> detect_anomalies -> enrich (logs+events) -> classify (LLM)
  -> summarize (severity sort) -> notify (optional Slack)
"""
from typing import Any, TypedDict

import httpx
from langgraph.graph import END, START, StateGraph

from common.config import SLACK_WEBHOOK_URL

from . import k8s_client, llm_service

# Severity ordering for sorting findings (most severe first).
_SEVERITY_RANK = {"P1": 0, "P2": 1, "P3": 2, "P4": 3}


class K8sAnalyzerState(TypedDict, total=False):
    run_id: str
    requester_id: int
    namespaces: list[str]
    tail_lines: int
    dry_run: bool
    scanned_pods: int
    anomalies: list[dict[str, Any]]
    findings: list[dict[str, Any]]
    notified: bool
    errors: list[str]


def collect_pods(state: K8sAnalyzerState) -> dict:
    try:
        pods = k8s_client.list_pods(state.get("namespaces") or None)
        return {"scanned_pods": len(pods), "anomalies": k8s_client.detect_anomalies(pods)}
    except k8s_client.K8sUnavailable as exc:
        return {"scanned_pods": 0, "anomalies": [], "errors": [str(exc)]}
    except Exception as exc:  # noqa: BLE001 - cluster unreachable / API error
        return {
            "scanned_pods": 0,
            "anomalies": [],
            "errors": [f"Kubernetes API call failed: {exc}"],
        }


def enrich_and_classify(state: K8sAnalyzerState) -> dict:
    """Fetch logs + events for each anomaly and classify it with Groq."""
    if state.get("errors"):
        return {"findings": []}

    tail_lines = state.get("tail_lines", 200)
    findings: list[dict[str, Any]] = []
    errors: list[str] = []

    for anomaly in state.get("anomalies", []):
        ns, pod, container = anomaly["namespace"], anomaly["pod"], anomaly["container"]
        try:
            logs = k8s_client.fetch_logs(ns, pod, container, tail_lines)
            events = k8s_client.recent_events(ns, pod)
        except Exception as exc:  # noqa: BLE001 - keep scanning other pods
            logs, events = "", []
            errors.append(f"{ns}/{pod}: could not enrich ({exc})")

        verdict = llm_service.classify(anomaly, logs, events)
        findings.append(
            {
                "namespace": ns,
                "pod": pod,
                "container": container,
                "reason": anomaly["reason"],
                "restart_count": anomaly.get("restart_count", 0),
                "log_excerpt": (logs or "")[-2000:],
                **verdict,
            }
        )

    return {"findings": findings, "errors": [*state.get("errors", []), *errors]}


def summarize(state: K8sAnalyzerState) -> dict:
    findings = sorted(
        state.get("findings", []),
        key=lambda f: _SEVERITY_RANK.get(f.get("severity", "P4"), 3),
    )
    return {"findings": findings}


def _slack_payload(findings: list[dict[str, Any]]) -> dict:
    if not findings:
        text = ":white_check_mark: K8s scan found no anomalies."
    else:
        lines = [f":rotating_light: *{len(findings)} Kubernetes anomalies detected*"]
        for f in findings:
            lines.append(
                f"• *{f['severity']}* `{f['namespace']}/{f['pod']}` — "
                f"{f['anomaly_type']}: {f['root_cause']} "
                f"_Fix: {f['suggested_fix']}_"
            )
        text = "\n".join(lines)
    return {"text": text}


def notify(state: K8sAnalyzerState) -> dict:
    findings = state.get("findings", [])
    if state.get("dry_run", True) or not SLACK_WEBHOOK_URL:
        return {"notified": False}
    try:
        resp = httpx.post(SLACK_WEBHOOK_URL, json=_slack_payload(findings), timeout=10)
        resp.raise_for_status()
        return {"notified": True}
    except Exception as exc:  # noqa: BLE001
        return {"notified": False, "errors": [*state.get("errors", []), f"Slack notify failed: {exc}"]}


def build_graph():
    builder = StateGraph(K8sAnalyzerState)
    builder.add_node("collect_pods", collect_pods)
    builder.add_node("enrich_and_classify", enrich_and_classify)
    builder.add_node("summarize", summarize)
    builder.add_node("notify", notify)

    builder.add_edge(START, "collect_pods")
    builder.add_edge("collect_pods", "enrich_and_classify")
    builder.add_edge("enrich_and_classify", "summarize")
    builder.add_edge("summarize", "notify")
    builder.add_edge("notify", END)
    return builder.compile()


graph = build_graph()


def run_analyzer(initial_state: K8sAnalyzerState) -> K8sAnalyzerState:
    return graph.invoke(initial_state)
