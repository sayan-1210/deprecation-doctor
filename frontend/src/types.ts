export type LibraryName = "pydantic" | "pandas" | "numpy" | "sqlalchemy";

export interface LibraryInfo {
  versions: string[];
  latest: string | null;
}

export interface LibrariesResponse {
  libraries: Record<string, LibraryInfo>;
}

export interface Citation {
  title: string;
  url: string;
  quote: string;
}

export interface Finding {
  line: number;
  symbol: string;
  status: "removed" | "deprecated" | "legacy" | "possible";
  since: string | null;
  replacement: string | null;
  explanation: string;
  citations: Citation[];
}

export interface CheckResponse {
  findings: Finding[];
  suggested_code: string | null;
  degraded: boolean;
  notices: string[];
}

export interface AskResponse {
  answer: string;
  citations: Citation[];
  found: boolean;
}

export interface EvalFailingCase {
  id: string;
  library: string;
  version: string;
  expected?: string[];
  predicted?: string[];
  reason?: string;
}

export interface RetrievalEvalReport {
  total_questions: number;
  top_k: number;
  target_hit_at_5: number;
  bm25_hit_at_5: number;
  dense_hit_at_5: number;
  hybrid_hit_at_5: number;
}

export interface EvalsResponse {
  date: string;
  commit: string;
  total_cases: number;
  libraries: string[];
  metrics: Record<string, number>;
  targets: Record<string, number>;
  failing_cases: EvalFailingCase[];
  retrieval?: RetrievalEvalReport;
}

export interface ApiErrorBody {
  error?: {
    code?: string;
    message?: string;
    line?: number;
  };
}
