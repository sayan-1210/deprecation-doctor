import { useEffect, useState } from "react";
import type { EvalsResponse } from "./types";

export function EvalsPage() {
  const [data, setData] = useState<EvalsResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    fetch("/api/evals")
      .then(async (res) => {
        if (!res.ok) {
          throw new Error("Evaluation results are not available yet.");
        }
        return (await res.json()) as EvalsResponse;
      })
      .then((json) => {
        if (active) setData(json);
      })
      .catch((err: unknown) => {
        if (active) setError(err instanceof Error ? err.message : "Failed to load evals.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  if (loading) {
    return (
      <section className="panel">
        <p>Loading evaluation results...</p>
      </section>
    );
  }

  if (error || !data) {
    return (
      <section className="panel">
        <div className="error-box" role="alert">
          {error ?? "No evaluation data found."}
        </div>
      </section>
    );
  }

  return (
    <section className="panel">
      <h1 className="lead">Evaluation results</h1>
      <p className="muted">
        {data.total_cases} cases ({data.libraries.join(", ")}) &middot; date: {data.date} &middot;
        commit: <span className="mono">{data.commit}</span>
      </p>

      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Metric</th>
              <th>Score</th>
              <th>Target</th>
              <th>Date</th>
              <th>Commit</th>
            </tr>
          </thead>
          <tbody>
            {Object.entries(data.metrics).map(([metric, score]) => (
              <tr key={metric}>
                <td>{metric}</td>
                <td className="mono">{score.toFixed(4)}</td>
                <td className="mono">{(data.targets[metric] ?? 0).toFixed(2)}</td>
                <td>{data.date}</td>
                <td className="mono">{data.commit}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {data.retrieval && (
        <>
          <h2 className="lead">Retrieval comparison (hit@{data.retrieval.top_k})</h2>
          <p className="muted">{data.retrieval.total_questions} questions</p>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Method</th>
                  <th>hit@{data.retrieval.top_k}</th>
                  <th>Target</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td>BM25 only (SQLite FTS5)</td>
                  <td className="mono">{data.retrieval.bm25_hit_at_5.toFixed(4)}</td>
                  <td className="mono">{data.retrieval.target_hit_at_5.toFixed(2)}</td>
                </tr>
                <tr>
                  <td>Dense only (Gemini + NumPy)</td>
                  <td className="mono">{data.retrieval.dense_hit_at_5.toFixed(4)}</td>
                  <td className="mono">{data.retrieval.target_hit_at_5.toFixed(2)}</td>
                </tr>
                <tr>
                  <td>Hybrid (RRF fusion)</td>
                  <td className="mono">{data.retrieval.hybrid_hit_at_5.toFixed(4)}</td>
                  <td className="mono">{data.retrieval.target_hit_at_5.toFixed(2)}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </>
      )}

      <h2 className="lead">Failing cases ({data.failing_cases.length})</h2>
      {data.failing_cases.length === 0 ? (
        <p className="muted">No failing detection cases in this run.</p>
      ) : (
        data.failing_cases.map((fc) => (
          <article key={fc.id} className="card">
            <p className="mono">
              <strong>{fc.id}</strong> ({fc.library} {fc.version})
            </p>
            {fc.reason && <p>{fc.reason}</p>}
            {fc.expected && <p className="muted">Expected: {fc.expected.join(", ") || "none"}</p>}
            {fc.predicted && (
              <p className="muted">Predicted: {fc.predicted.join(", ") || "none"}</p>
            )}
          </article>
        ))
      )}
    </section>
  );
}
