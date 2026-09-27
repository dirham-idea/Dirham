export type DiffLine = { type: "same" | "added" | "removed"; text: string };

// Classic LCS-based line diff — presentational only (no new dependency).
// `oldLines` is the baseline (e.g. the server's current content), `newLines`
// the comparison (e.g. the caller's local draft): "removed" only exists in
// old, "added" only exists in new.
export function diffLines(oldText: string, newText: string): DiffLine[] {
  const oldLines = oldText.split("\n");
  const newLines = newText.split("\n");
  const n = oldLines.length;
  const m = newLines.length;

  // Guards the O(n*m) DP table against pathologically large documents —
  // falls back to a coarse "everything changed" view rather than hanging
  // the tab on a multi-thousand-line contract.
  if (n * m > 4_000_000) {
    return [
      ...oldLines.map((text) => ({ type: "removed" as const, text })),
      ...newLines.map((text) => ({ type: "added" as const, text })),
    ];
  }

  const dp: number[][] = Array.from({ length: n + 1 }, () => new Array(m + 1).fill(0));
  for (let i = n - 1; i >= 0; i--) {
    for (let j = m - 1; j >= 0; j--) {
      dp[i][j] =
        oldLines[i] === newLines[j] ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1]);
    }
  }

  const result: DiffLine[] = [];
  let i = 0;
  let j = 0;
  while (i < n && j < m) {
    if (oldLines[i] === newLines[j]) {
      result.push({ type: "same", text: oldLines[i] });
      i++;
      j++;
    } else if (dp[i + 1][j] >= dp[i][j + 1]) {
      result.push({ type: "removed", text: oldLines[i] });
      i++;
    } else {
      result.push({ type: "added", text: newLines[j] });
      j++;
    }
  }
  while (i < n) {
    result.push({ type: "removed", text: oldLines[i] });
    i++;
  }
  while (j < m) {
    result.push({ type: "added", text: newLines[j] });
    j++;
  }
  return result;
}
