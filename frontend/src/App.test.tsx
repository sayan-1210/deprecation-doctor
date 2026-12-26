import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";

const mockLibraries = {
  libraries: {
    pydantic: { versions: ["1.10.26", "2.10.6"], latest: "2.10.6" },
  },
};

afterEach(() => {
  vi.restoreAllMocks();
  window.history.pushState({}, "", "/");
});

describe("Deprecation Doctor UI", () => {
  it("checks code, displays findings and diff, and handles empty state", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url === "/api/libraries") {
        return new Response(JSON.stringify(mockLibraries), { status: 200 });
      }
      if (url === "/api/check") {
        return new Response(
          JSON.stringify({
            findings: [
              {
                line: 4,
                symbol: "pydantic.BaseModel.dict",
                status: "deprecated",
                since: "2.0",
                replacement: "model_dump",
                explanation: "Use model_dump() in Pydantic v2.",
                citations: [
                  {
                    title: "Pydantic V2 Migration Guide",
                    url: "https://pydantic.dev/docs/validation/latest/get-started/migration/",
                    quote: "`dict()` | `model_dump()`",
                  },
                ],
              },
            ],
            suggested_code: "user.model_dump()",
            degraded: false,
            notices: [],
          }),
          { status: 200 },
        );
      }
      return new Response("{}", { status: 404 });
    });

    render(<App />);
    await waitFor(() => expect(screen.getByLabelText("Version")).toHaveValue("2.10.6"));
    await user.click(screen.getByRole("button", { name: "Try an example" }));
    await user.click(screen.getByRole("button", { name: "Check code" }));

    await waitFor(() => expect(screen.getByText("1 deprecated")).toBeInTheDocument());
    expect(screen.getByText("AI suggestion, review before use")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Copy" })).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith("/api/check", expect.anything());
  });

  it("renders honest empty message when no findings exist", async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url === "/api/libraries") {
        return new Response(JSON.stringify(mockLibraries), { status: 200 });
      }
      return new Response(
        JSON.stringify({ findings: [], suggested_code: null, degraded: false, notices: [] }),
        { status: 200 },
      );
    });

    render(<App />);
    await waitFor(() => expect(screen.getByLabelText("Version")).toHaveValue("2.10.6"));
    await user.type(screen.getByLabelText("Your code"), "x = 1");
    await user.click(screen.getByRole("button", { name: "Check code" }));

    await waitFor(() =>
      expect(
        screen.getByText(/No known issue found for pydantic 2\.10\.6/i),
      ).toBeInTheDocument(),
    );
  });

  it("switches to Ask the docs tab and displays grounded answer", async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url === "/api/libraries") {
        return new Response(JSON.stringify(mockLibraries), { status: 200 });
      }
      return new Response(
        JSON.stringify({
          answer: "Use model_dump() instead of dict().",
          found: true,
          citations: [
            {
              title: "Migration Guide",
              url: "https://pydantic.dev/docs/validation/latest/get-started/migration/",
              quote: "`dict()` | `model_dump()`",
            },
          ],
        }),
        { status: 200 },
      );
    });

    render(<App />);
    await waitFor(() => expect(screen.getByLabelText("Version")).toHaveValue("2.10.6"));
    await user.click(screen.getByRole("tab", { name: "Ask the docs" }));
    await user.type(screen.getByLabelText("Your question"), "What replaces dict?");
    await user.click(screen.getByRole("button", { name: "Ask the docs" }));

    await waitFor(() =>
      expect(screen.getByText("Use model_dump() instead of dict().")).toBeInTheDocument(),
    );
  });

  it("renders evals page at /evals", async () => {
    window.history.pushState({}, "", "/evals");
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url === "/api/libraries") {
        return new Response(JSON.stringify(mockLibraries), { status: 200 });
      }
      return new Response(
        JSON.stringify({
          date: "2026-12-26",
          commit: "abc1234",
          total_cases: 20,
          libraries: ["pydantic"],
          metrics: { detection_precision: 1.0 },
          targets: { detection_precision: 0.95 },
          failing_cases: [],
          retrieval: {
            total_questions: 7,
            top_k: 5,
            target_hit_at_5: 0.8,
            bm25_hit_at_5: 0.8571,
            dense_hit_at_5: 1.0,
            hybrid_hit_at_5: 1.0,
          },
        }),
        { status: 200 },
      );
    });

    render(<App />);
    await waitFor(() => expect(screen.getByText("detection_precision")).toBeInTheDocument());
    expect(screen.getByText("Hybrid (RRF fusion)")).toBeInTheDocument();
  });

  it("renders script tags strictly as text (no HTML injection)", async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url === "/api/libraries") {
        return new Response(JSON.stringify(mockLibraries), { status: 200 });
      }
      return new Response(
        JSON.stringify({
          findings: [
            {
              line: 1,
              symbol: "pydantic.BaseModel.dict",
              status: "deprecated",
              since: "2.0",
              replacement: "model_dump",
              explanation: "<script>alert('xss')</script>",
              citations: [],
            },
          ],
          suggested_code: null,
          degraded: false,
          notices: [],
        }),
        { status: 200 },
      );
    });

    render(<App />);
    await waitFor(() => expect(screen.getByLabelText("Version")).toHaveValue("2.10.6"));
    await user.type(screen.getByLabelText("Your code"), "x = '<script>alert(1)</script>'");
    await user.click(screen.getByRole("button", { name: "Check code" }));

    await waitFor(() =>
      expect(screen.getByText("<script>alert('xss')</script>")).toBeInTheDocument(),
    );
    expect(document.querySelector("script")).toBeNull();
  });
});
