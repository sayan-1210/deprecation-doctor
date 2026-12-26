import { useEffect, useState } from "react";
import { AskTab } from "./AskTab";
import { CheckTab } from "./CheckTab";
import { EvalsPage } from "./EvalsPage";
import type { LibrariesResponse } from "./types";

const GITHUB_URL = "https://github.com/sayan-1210/deprecation-doctor";

export function App() {
  const isEvals = window.location.pathname === "/evals";
  const [tab, setTab] = useState<"check" | "ask">("check");
  const [libraries, setLibraries] = useState<LibrariesResponse["libraries"]>({});
  const [selectedLibrary, setSelectedLibrary] = useState("pydantic");
  const [selectedVersion, setSelectedVersion] = useState("");

  useEffect(() => {
    let active = true;
    fetch("/api/libraries")
      .then((res) => res.json() as Promise<LibrariesResponse>)
      .then((data) => {
        if (!active) return;
        const libs = data.libraries ?? {};
        setLibraries(libs);
        const firstLib = libs.pydantic ? "pydantic" : Object.keys(libs)[0];
        if (firstLib) {
          setSelectedLibrary(firstLib);
          const vers = libs[firstLib]?.versions ?? [];
          setSelectedVersion(libs[firstLib]?.latest ?? vers[vers.length - 1] ?? "");
        }
      })
      .catch(() => {
        // Leave selector gracefully empty; API call error banner guides user.
      });
    return () => {
      active = false;
    };
  }, []);

  function handleLibraryChange(lib: string) {
    setSelectedLibrary(lib);
    const vers = libraries[lib]?.versions ?? [];
    setSelectedVersion(libraries[lib]?.latest ?? vers[vers.length - 1] ?? "");
  }

  return (
    <div className="page">
      <header className="header">
        <a href="/" className="brand">
          Deprecation Doctor
        </a>
        <nav className="nav" aria-label="Primary">
          <a href="/evals" aria-current={isEvals ? "page" : undefined}>
            Evals
          </a>
          <a href={GITHUB_URL} target="_blank" rel="noopener noreferrer">
            GitHub
          </a>
        </nav>
      </header>

      <main>
        {isEvals ? (
          <EvalsPage />
        ) : (
          <>
            <div className="tabs" role="tablist" aria-label="Mode">
              <button
                id="tab-check"
                type="button"
                role="tab"
                className="tab"
                aria-selected={tab === "check"}
                onClick={() => setTab("check")}
              >
                Check code
              </button>
              <button
                id="tab-ask"
                type="button"
                role="tab"
                className="tab"
                aria-selected={tab === "ask"}
                onClick={() => setTab("ask")}
              >
                Ask the docs
              </button>
            </div>

            {tab === "check" ? (
              <CheckTab
                libraries={libraries}
                selectedLibrary={selectedLibrary}
                selectedVersion={selectedVersion}
                onLibraryChange={handleLibraryChange}
                onVersionChange={setSelectedVersion}
              />
            ) : (
              <AskTab
                libraries={libraries}
                selectedLibrary={selectedLibrary}
                selectedVersion={selectedVersion}
                onLibraryChange={handleLibraryChange}
                onVersionChange={setSelectedVersion}
              />
            )}
          </>
        )}
      </main>
    </div>
  );
}
