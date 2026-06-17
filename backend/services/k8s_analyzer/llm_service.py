"""Groq-backed helpers for the k8s_analyzer graph."""
import json
from typing import Any

from common import groq_clients as groq

from . import prompts

VALID_SEVERITIES = {"P1", "P2", "P3", "P4"}


def _safe_json(raw: str, fallback: dict[str, Any]) -> dict[str, Any]:
    try:
        parsed = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return fallback
    return parsed if isinstance(parsed, dict) else fallback


def classify(anomaly: dict, logs: str, events: list[str]) -> dict[str, Any]:
    """Ask Groq to turn a raw anomaly + logs into a structured finding."""
    fallback = {
        "anomaly_type": anomaly.get("reason", "Unknown"),
        "root_cause": "Could not determine root cause from available signals.",
        "suggested_fix": "Inspect pod events and logs manually.",
        "severity": "P3",
        "confidence": 0.0,
    }
    raw = groq.chat(
        prompts.classify_anomaly_messages(anomaly, logs, events),
        json_mode=True,
    )
    parsed = _safe_json(raw, fallback)

    severity = str(parsed.get("severity", "P3")).upper().strip()
    if severity not in VALID_SEVERITIES:
        severity = "P3"
    try:
        confidence = float(parsed.get("confidence", 0.0))
    except (TypeError, ValueError):
        confidence = 0.0

    return {
        "anomaly_type": str(parsed.get("anomaly_type") or anomaly.get("reason", "Unknown")),
        "root_cause": str(parsed.get("root_cause") or fallback["root_cause"]),
        "suggested_fix": str(parsed.get("suggested_fix") or fallback["suggested_fix"]),
        "severity": severity,
        "confidence": max(0.0, min(1.0, confidence)),
    }
