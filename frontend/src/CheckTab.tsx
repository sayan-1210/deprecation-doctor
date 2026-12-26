import { useEffect, useState, type FormEvent, type KeyboardEvent } from "react";
import { computeLineDiff, safeExternalUrl } from "./diff";
import type { ApiErrorBody, CheckResponse, Finding, LibrariesResponse } from "./types";

const MAX_CODE_CHARS = 20_000;

const EXAMPLES: Record<string, string> = {
  pydantic: `from pydantic import BaseModel, Field, validator

class User(BaseModel):
    name: str = Field(..., regex="^[a-z]+$")

    class Config:
        orm_mode = True

    @validator("name")
    def strip_name(cls, v):
        return v.strip()

user = User(name="alice")
print(user.dict())
`,
  pandas: `import pandas as pd

df = pd.read_csv("sales.csv")
df = df.append({"total": 10}, ignore_index=True)
for col, series in df.iteritems():
    print(col)
`,
  numpy: `import numpy as np

x = np.float(1.5)
val = np.NaN
result = np.product([1, 2, 3])
`,
  sqlalchemy: `from sqlalchemy import create_engine
from sqlalchemy.orm import Session

engine = create_engine("sqlite:///:memory:")
engine.execute("select 1")
session = Session(engine)
user = session.query(object).get(1)
`,
};

function formatSummary(findings: Finding[]): string {
  const counts: Record<string, number> = {};
  for (const f of findings) {
    counts[f.status] = (counts[f.status] ?? 0) + 1;
  }
  const order: Finding["status"][] = ["removed", "deprecated", "legacy", "possible"];
  const parts = order.filter((k) => counts[k]).map((k) => `${counts[k]} ${k}`);
  return parts.join(", ");
}

interface CheckTabProps {
  libraries: LibrariesResponse["libraries"];
  selectedLibrary: string;
  selectedVersion: string;
  onLibraryChange: (lib: string) => void;
  onVersionChange: (ver: string) => void;
}

export function CheckTab({
  libraries,
  selectedLibrary,
  selectedVersion,
  onLibraryChange,
  onVersionChange,
}: CheckTabProps) {
  const [code, setCode] = useState("");
  const [checkedCode, setCheckedCode] = useState("");
  const [loading, setLoading] = useState(false);
  const [slowNotice, setSlowNotice] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<CheckResponse | null>(null);
  const [copied, setCopied] = useState(false);

  const libNames = Object.keys(libraries);
  const versions = libraries[selectedLibrary]?.versions ?? [];

  useEffect(() => {
    if (!loading) {
      setSlowNotice(false);
      return;
    }
    const timer = window.setTimeout(() => setSlowNotice(true), 4000);
    return () => window.clearTimeout(timer);
  }, [loading]);

  async function runCheck() {
    if (!code.trim()) {
      setError("Paste some Python code first, or click Try an example.");
      return;
    }
    if (!selectedVersion) {
      setError("Choose a library version before checking.");
      return;
    }
    setLoading(true);
    setError(null);
    setResult(null);
    setCopied(false);

    try {
      const response = await fetch("/api/check", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          code,
          library: selectedLibrary,
          version: selectedVersion,
        }),
      });
      const data = (await response.json()) as CheckResponse & ApiErrorBody;
      if (!response.ok) {
        const linePrefix = data.error?.line ? `Line ${data.error.line}: ` : "";
        setError(
          `${linePrefix}${data.error?.message ?? "Could not check the code. Please try again."}`,
        );
        return;
      }
      setCheckedCode(code);
      setResult(data);
    } catch {
      setError("Network error while reaching the server. Please check your connection and retry.");
    } finally {
      setLoading(false);
    }
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    void runCheck();
  }

  function handleKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
      e.preventDefault();
      void runCheck();
    }
  }

  function handleExample() {
    setCode(EXAMPLES[selectedLibrary] ?? EXAMPLES.pydantic);
    setError(null);
  }

  async function handleCopy() {
    if (!result?.suggested_code) return;
    try {
      await navigator.clipboard.writeText(result.suggested_code);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  }

  const diffLines =
    result?.suggested_code != null ? computeLineDiff(checkedCode, result.suggested_code) : [];

  return (
    <section className="panel" aria-labelledby="tab-check">
      <p className="lead">Paste Python code. See what&apos;s outdated in your library version.</p>

      <form onSubmit={handleSubmit}>
        <div className="row">
          <div className="field">
            <label htmlFor="check-library">Library</label>
            <select
              id="check-library"
              value={selectedLibrary}
              onChange={(e) => onLibraryChange(e.target.value)}
            >
              {libNames.length === 0 ? (
                <option value="pydantic">pydantic</option>
              ) : (
                libNames.map((name) => (
                  <option key={name} value={name}>
                    {name}
                  </option>
                ))
              )}
            </select>
          </div>
          <div className="field">
            <label htmlFor="check-version">Version</label>
            <select
              id="check-version"
              value={selectedVersion}
              onChange={(e) => onVersionChange(e.target.value)}
            >
              {versions.length === 0 ? (
                <option value="">Loading...</option>
              ) : (
                [...versions].reverse().map((ver) => (
                  <option key={ver} value={ver}>
                    {ver}
                  </option>
                ))
              )}
            </select>
          </div>
        </div>

        <div className="meta-row">
          <label htmlFor="code-input">Your code</label>
          <span className="counter" aria-live="off">
            {code.length} / {MAX_CODE_CHARS}
          </span>
        </div>
        <textarea
          id="code-input"
          value={code}
          maxLength={MAX_CODE_CHARS}
          onChange={(e) => setCode(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="from pydantic import BaseModel..."
          spellCheck={false}
        />

        <div className="actions">
          <button type="submit" className="btn btn-primary" disabled={loading}>
            {loading && <span className="spinner" aria-hidden="true" />}
            {loading ? "Checking..." : "Check code"}
          </button>
          <button type="button" className="btn" onClick={handleExample} disabled={loading}>
            Try an example
          </button>
          {slowNotice && (
            <span className="muted" role="status">
              The free server is waking up. This can take about a minute.
            </span>
          )}
        </div>

        <p className="privacy-note">
          Code is sent to Google&apos;s Gemini API, which may use free-tier input to improve its
          products. Don&apos;t paste secrets or private code.
        </p>
      </form>

      <div className="results" aria-live="polite">
        {error && (
          <div className="error-box" role="alert">
            {error}
          </div>
        )}

        {result && (
          <>
            {result.notices.map((notice, idx) => (
              <p key={idx} className="notice">
                {notice}
              </p>
            ))}

            {result.findings.length === 0 ? (
              <p className="summary">
                No known issue found for {selectedLibrary} {selectedVersion}. This does not prove
                the code is correct.
              </p>
            ) : (
              <>
                <p className="summary">{formatSummary(result.findings)}</p>
                {result.findings.map((finding, idx) => (
                  <article
                    key={`${finding.line}-${finding.symbol}-${idx}`}
                    className={`card ${finding.status === "possible" ? "card-possible" : ""}`}
                  >
                    <div className="card-head">
                      <span className={`badge badge-${finding.status}`}>{finding.status}</span>
                      <span className="muted">Line {finding.line}</span>
                      {finding.since && <span className="muted">since {finding.since}</span>}
                    </div>
                    <p className="mono">
                      <strong>{finding.symbol}</strong>
                      {finding.replacement ? ` → ${finding.replacement}` : ""}
                    </p>
                    <p>{finding.explanation}</p>
                    {finding.citations.map((cit, cIdx) => {
                      const safeUrl = safeExternalUrl(cit.url);
                      return (
                        <div key={cIdx}>
                          <blockquote className="quote">{cit.quote}</blockquote>
                          {safeUrl ? (
                            <p className="muted">
                              Source:{" "}
                              <a href={safeUrl} target="_blank" rel="noopener noreferrer">
                                {cit.title}
                              </a>
                            </p>
                          ) : (
                            <p className="muted">Source: {cit.title}</p>
                          )}
                        </div>
                      );
                    })}
                  </article>
                ))}
              </>
            )}

            {result.suggested_code && (
              <section className="diff-section" aria-label="Suggested updated code">
                <div className="diff-header">
                  <strong>AI suggestion, review before use</strong>
                  <button type="button" className="btn" onClick={() => void handleCopy()}>
                    {copied ? "Copied" : "Copy"}
                  </button>
                </div>
                <pre className="diff-box">
                  <code>
                    {diffLines.map((line, i) => (
                      <span
                        key={i}
                        className={`diff-line ${
                          line.kind === "add"
                            ? "diff-add"
                            : line.kind === "remove"
                              ? "diff-remove"
                              : ""
                        }`}
                      >
                        {line.kind === "add" ? "+ " : line.kind === "remove" ? "- " : "  "}
                        {line.text}
                        {"\n"}
                      </span>
                    ))}
                  </code>
                </pre>
              </section>
            )}
          </>
        )}
      </div>
    </section>
  );
}
