export const DATA_DEADLINE_MS = 10_000;

export async function fetchText(
  url: string, options: RequestInit = {}, deadlineMs = DATA_DEADLINE_MS,
): Promise<string> {
  const controller = new AbortController();
  const signal = options.signal
    ? AbortSignal.any([options.signal, controller.signal]) : controller.signal;
  const timer = setTimeout(() => controller.abort(), deadlineMs);
  try {
    const response = await fetch(url, { ...options, signal });
    if (!response.ok) throw new Error("Data unavailable");
    return await response.text();
  } finally {
    clearTimeout(timer);
  }
}
