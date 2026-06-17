"""Prompt builders for Groq-powered Kubernetes anomaly classification."""


def classify_anomaly_messages(
    anomaly: dict,
    logs: str,
    events: list[str],
) -> list[dict[str, str]]:
    events_block = "\n".join(events) if events else "(no recent events)"
    logs_block = logs.strip() if logs and logs.strip() else "(no logs captured)"
    return [
        {
            "role": "system",
            "content": (
                "You are an SRE assistant analyzing an unhealthy Kubernetes pod. "
                "Return ONLY a valid JSON object with exactly these keys: "
                "anomaly_type (string), root_cause (one concise sentence), "
                "suggested_fix (one concise, actionable sentence), "
                "severity (one of P1, P2, P3, P4 where P1 is most severe and "
                "customer-impacting), confidence (a number from 0 to 1). "
                "Base the severity on blast radius and likely customer impact. "
                "Do not wrap the JSON in Markdown fences."
            ),
        },
        {
            "role": "user",
            "content": (
                f"Pod: {anomaly.get('pod')}\n"
                f"Namespace: {anomaly.get('namespace')}\n"
                f"Container: {anomaly.get('container')}\n"
                f"Detected reason: {anomaly.get('reason')}\n"
                f"Detail: {anomaly.get('detail')}\n"
                f"Restart count: {anomaly.get('restart_count')}\n\n"
                f"Recent events:\n{events_block}\n\n"
                f"Recent logs (tail):\n{logs_block}"
            ),
        },
    ]
