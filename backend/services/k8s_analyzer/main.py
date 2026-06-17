"""k8s_analyzer service (:9006).

Kubernetes log analysis & anomaly detection agent. Lists pods, detects
anomalies (CrashLoopBackOff, OOMKilled, ImagePullBackOff, high restarts),
classifies them with Groq, and optionally notifies Slack. Exposed through the
API gateway under /k8s/*.
"""
from fastapi import FastAPI

from .routers.agent import router as agent_router

app = FastAPI(title="k8s-analyzer-service")
app.include_router(agent_router)


@app.get("/")
def health():
    return {"status": "ok", "service": "k8s_analyzer"}
