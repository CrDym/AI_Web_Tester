export interface LinkedLogItem {
  /** 日志在原始 logs 数组中的下标 */
  index: number;
  /** 日志原文 */
  text: string;
  /** 日志时间戳（毫秒），0 或缺失表示未知 */
  ts: number;
  /** 最近截图在 screenshots 数组中的下标；null 表示无法联动 */
  shotIndex: number | null;
}

export function findNearestLogIndex(
  logTs: number[] | undefined,
  targetMs: number,
): number | null {
  if (!Array.isArray(logTs) || logTs.length === 0) return null;
  if (!Number.isFinite(targetMs) || targetMs <= 0) return null;

  let bestIndex: number | null = null;
  let bestDiff = Infinity;

  for (let i = 0; i < logTs.length; i++) {
    const ts = logTs[i];
    if (!Number.isFinite(ts) || ts <= 0) continue;
    const diff = Math.abs(ts - targetMs);
    if (diff < bestDiff) {
      bestDiff = diff;
      bestIndex = i;
    }
  }

  return bestIndex;
}

export function findNearestShotIndex(
  shots: Array<{ ts: number }>,
  targetMs: number,
): number | null {
  if (!Array.isArray(shots) || shots.length === 0) return null;
  if (!Number.isFinite(targetMs) || targetMs <= 0) return null;

  let bestIndex: number | null = null;
  let bestDiff = Infinity;

  for (let i = 0; i < shots.length; i++) {
    const ts = shots[i]?.ts;
    if (!Number.isFinite(ts) || ts <= 0) continue;
    const diff = Math.abs(ts - targetMs);
    if (diff < bestDiff) {
      bestDiff = diff;
      bestIndex = i;
    }
  }

  return bestIndex;
}

export function getShotLogHint(
  logTs: number[] | undefined,
  logIndex: number | null,
): string {
  const hasUsableTs = Array.isArray(logTs) && logTs.some((t) => Number.isFinite(t) && t > 0);
  if (!hasUsableTs || logIndex === null) {
    return '该运行日志没有时间信息，无法联动';
  }
  return `对应日志第 ${logIndex + 1} 条`;
}

export function linkLogs(
  logs: string[],
  logTs: number[] | undefined,
  screenshots: Array<{ ts: number }>,
): LinkedLogItem[] {
  return logs.map((text, index) => {
    const ts = logTs?.[index] ?? 0;
    const shotIndex = Number.isFinite(ts) && ts > 0
      ? findNearestShotIndex(screenshots, ts)
      : null;
    return { index, text, ts, shotIndex };
  });
}
