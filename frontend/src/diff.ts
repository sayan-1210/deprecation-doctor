export interface DiffLine {
  kind: "same" | "remove" | "add";
  text: string;
}

/**
 * Simple deterministic line diff using LCS so we avoid any external diff dependency.
 */
export function computeLineDiff(original: string, updated: string): DiffLine[] {
  const a = original.replace(/\r\n/g, "\n").split("\n");
  const b = updated.replace(/\r\n/g, "\n").split("\n");
  const m = a.length;
  const n = b.length;

  const dp: number[][] = Array.from({ length: m + 1 }, () => new Array<number>(n + 1).fill(0));
  for (let i = m - 1; i >= 0; i--) {
    for (let j = n - 1; j >= 0; j--) {
      if (a[i] === b[j]) {
        dp[i][j] = dp[i + 1][j + 1] + 1;
      } else {
        dp[i][j] = Math.max(dp[i + 1][j], dp[i][j + 1]);
      }
    }
  }

  const lines: DiffLine[] = [];
  let i = 0;
  let j = 0;
  while (i < m && j < n) {
    if (a[i] === b[j]) {
      lines.push({ kind: "same", text: a[i] });
      i++;
      j++;
    } else if (dp[i + 1][j] >= dp[i][j + 1]) {
      lines.push({ kind: "remove", text: a[i] });
      i++;
    } else {
      lines.push({ kind: "add", text: b[j] });
      j++;
    }
  }
  while (i < m) {
    lines.push({ kind: "remove", text: a[i] });
    i++;
  }
  while (j < n) {
    lines.push({ kind: "add", text: b[j] });
    j++;
  }
  return lines;
}

export function safeExternalUrl(url: string): string | null {
  try {
    const parsed = new URL(url);
    return parsed.protocol === "https:" ? parsed.toString() : null;
  } catch {
    return null;
  }
}
