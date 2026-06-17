import { useState } from "react";
import { api } from "../api";
import { Alert, Spinner } from "../components/ui.jsx";

const SEVERITY_STYLES = {
  P1: "border-rose-400/30 bg-rose-500/10 text-rose-200",
  P2: "border-orange-400/30 bg-orange-500/10 text-orange-200",
  P3: "border-amber-400/30 bg-amber-500/10 text-amber-200",
  P4: "border-sky-400/30 bg-sky-500/10 text-sky-200",
};

function FindingCard({ finding }) {
  const sev = SEVERITY_STYLES[finding.severity] || SEVERITY_STYLES.P4;
  return (
    <section className="card overflow-hidden">
      <div className="flex flex-col gap-3 border-b border-white/10 p-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-center gap-3">
          <span className={`rounded-md border px-2 py-1 text-xs font-bold ${sev}`}>
            {finding.severity}
          </span>
          <h2 className="text-base font-semibold text-white">
            {finding.namespace}/{finding.pod}
          </h2>
          <span className="rounded-md border border-white/10 bg-white/[0.04] px-2 py-1 text-xs text-slate-300">
            {finding.anomaly_type}
          </span>
        </div>
        <span className="text-xs text-slate-500">
          container: {finding.container} · restarts: {finding.restart_count} · confidence:{" "}
          {Math.round((finding.confidence ?? 0) * 100)}%
        </span>
      </div>
      <div className="space-y-3 p-4">
        <div>
          <p className="label">Root cause</p>
          <p className="text-sm text-slate-200">{finding.root_cause}</p>
        </div>
        <div>
          <p className="label">Suggested fix</p>
          <p className="text-sm text-brand-200">{finding.suggested_fix}</p>
        </div>
        {finding.log_excerpt && (
          <details>
            <summary className="cursor-pointer text-xs font-medium text-slate-400 hover:text-white">
              Log excerpt
            </summary>
            <pre className="mt-2 max-h-72 overflow-auto rounded-lg bg-black/30 p-3 text-xs leading-relaxed text-slate-300">
              <code>{finding.log_excerpt}</code>
            </pre>
          </details>
        )}
      </div>
    </section>
  );
}

export default function K8sAnalyzer() {
  const [namespaces, setNamespaces] = useState("");
  const [dryRun, setDryRun] = useState(true);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function onSubmit(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const nsList = namespaces
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
      const data = await api.post("/k8s/scan", {
        namespaces: nsList,
        dry_run: dryRun,
      });
      setResult(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto max-w-5xl">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="heading text-3xl font-bold text-white">
            K8s Anomaly Detection Agent
          </h1>
          <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-400">
            Scans your EKS cluster for unhealthy pods (CrashLoopBackOff, OOMKilled,
            ImagePullBackOff, high restart counts), pulls the offending logs and events, and
            uses AI to produce a root-cause analysis, suggested fix, and P1–P4 severity for
            each finding. Optionally posts a summary to Slack.
          </p>
        </div>
        {busy && <Spinner label="Scanning cluster..." />}
      </div>

      <form onSubmit={onSubmit} className="card mt-6 p-5">
        <label className="label" htmlFor="k8s-namespaces">
          Namespaces (comma-separated, blank = default namespaces)
        </label>
        <input
          id="k8s-namespaces"
          className="input text-sm"
          value={namespaces}
          onChange={(e) => setNamespaces(e.target.value)}
          placeholder="default, hirevoice, kube-system"
          disabled={busy}
        />
        <div className="mt-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <label className="flex items-center gap-2 text-sm text-slate-300">
            <input
              type="checkbox"
              checked={dryRun}
              onChange={(e) => setDryRun(e.target.checked)}
              disabled={busy}
            />
            Dry run (don&apos;t post to Slack)
          </label>
          <button type="submit" className="btn-primary w-full sm:w-auto" disabled={busy}>
            {busy ? "Scanning..." : "Scan cluster"}
          </button>
        </div>
      </form>

      <div className="mt-5 space-y-4">
        {error && <Alert tone="error">{error}</Alert>}
      </div>

      {result && (
        <div className="mt-6 space-y-4">
          <div className="flex flex-wrap items-center gap-4 text-sm text-slate-400">
            <span>
              Scanned <strong className="text-white">{result.scanned_pods}</strong> pods
            </span>
            <span>
              Findings: <strong className="text-white">{result.findings?.length || 0}</strong>
            </span>
            <span>Slack notified: {result.notified ? "yes" : "no"}</span>
          </div>

          {result.errors?.length > 0 && (
            <Alert tone="error">{result.errors.join(" · ")}</Alert>
          )}

          {result.findings?.length ? (
            result.findings.map((f, i) => <FindingCard key={`${f.namespace}-${f.pod}-${i}`} finding={f} />)
          ) : (
            <div className="card p-6 text-center text-sm text-slate-400">
              No anomalies detected. 🎉
            </div>
          )}
        </div>
      )}
    </div>
  );
}
