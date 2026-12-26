import { useState, type FormEvent } from "react";
import { safeExternalUrl } from "./diff";
import type { ApiErrorBody, AskResponse, LibrariesResponse } from "./types";

interface AskTabProps {
  libraries: LibrariesResponse["libraries"];
  selectedLibrary: string;
  selectedVersion: string;
  onLibraryChange: (lib: string) => void;
  onVersionChange: (ver: string) => void;
}

export function AskTab({
  libraries,
  selectedLibrary,
  selectedVersion,
  onLibraryChange,
  onVersionChange,
}: AskTabProps) {
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<AskResponse | null>(null);

  const libNames = Object.keys(libraries);
  const versions = libraries[selectedLibrary]?.versions ?? [];

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (question.trim().length < 3) {
      setError("Enter a question with at least 3 characters.");
      return;
    }
    setLoading(true);
    setError(null);
    setResult(null);

    try {
      const response = await fetch("/api/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          question: question.trim(),
          library: selectedLibrary,
          version: selectedVersion,
        }),
      });
      const data = (await response.json()) as AskResponse & ApiErrorBody;
      if (!response.ok) {
        setError(data.error?.message ?? "Could not answer right now. Please try again.");
        return;
      }
      setResult(data);
    } catch {
      setError("Network error while reaching the server. Please try again.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <section className="panel" aria-labelledby="tab-ask">
      <p className="lead">
        Ask a question about one library version. Answers come only from indexed official docs.
      </p>

      <form onSubmit={(e) => void handleSubmit(e)}>
        <div className="row">
          <div className="field">
            <label htmlFor="ask-library">Library</label>
            <select
              id="ask-library"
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
            <label htmlFor="ask-version">Version</label>
            <select
              id="ask-version"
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

        <div className="field">
          <div className="meta-row">
            <label htmlFor="ask-input">Your question</label>
            <span className="counter">{question.length} / 500</span>
          </div>
          <input
            id="ask-input"
            type="text"
            maxLength={500}
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="What replaces BaseModel.dict() in Pydantic v2?"
          />
        </div>

        <div className="actions">
          <button type="submit" className="btn btn-primary" disabled={loading}>
            {loading && <span className="spinner" aria-hidden="true" />}
            {loading ? "Searching docs..." : "Ask the docs"}
          </button>
        </div>
      </form>

      <div className="results" aria-live="polite">
        {error && (
          <div className="error-box" role="alert">
            {error}
          </div>
        )}

        {result && (
          <article className="card">
            {!result.found && <p className="muted">Not found in indexed official docs.</p>}
            <p>{result.answer}</p>
            {result.citations.map((cit, idx) => {
              const safeUrl = safeExternalUrl(cit.url);
              return (
                <div key={idx}>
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
        )}
      </div>
    </section>
  );
}
