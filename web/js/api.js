const FIRST_WAIT = 400;
const LONGEST_WAIT = 2000;
const TOLERATED_FAILURES = 5;

export class AnalysisError extends Error {
  constructor(code, message) {
    super(message);
    this.code = code;
  }
}

const pause = (milliseconds, signal) =>
  new Promise((resolve, reject) => {
    const timer = setTimeout(resolve, milliseconds);
    signal?.addEventListener("abort", () => {
      clearTimeout(timer);
      reject(signal.reason);
    });
  });

async function request(path, options) {
  let response;
  try {
    response = await fetch(path, options);
  } catch (error) {
    if (options?.signal?.aborted) throw error;
    throw new AnalysisError("offline");
  }
  const body = await response.json().catch(() => null);
  if (!response.ok) throw new AnalysisError(body?.code ?? "unexpected", body?.detail);
  return body;
}

// Começa a análise e acompanha até o fim, avisando cada etapa
export async function analyze(username, locale, { signal, onProgress } = {}) {
  let analysis = await request("/api/analyses", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, locale }),
    signal,
  });
  let wait = FIRST_WAIT;
  let failures = 0;
  while (analysis.status === "running") {
    onProgress?.(analysis);
    await pause(wait, signal);
    wait = Math.min(LONGEST_WAIT, wait * 1.25);
    try {
      analysis = await request(`/api/analyses/${analysis.id}?locale=${locale}`, { signal });
      failures = 0;
    } catch (error) {
      // Queda rápida de rede no meio de uma espera de minutos não derruba a análise
      failures += 1;
      if (error.code !== "offline" || failures >= TOLERATED_FAILURES) throw error;
    }
  }
  if (analysis.status === "failed") throw new AnalysisError(analysis.error.code, analysis.error.message);
  return analysis.profile;
}

export const loadExample = (locale) => request(`demo/${locale}.json`);
