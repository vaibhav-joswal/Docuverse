export type Account = { id: string; email: string | null; demo: boolean };
export type Space = { id: string; title: string };
export type Doc = {
  id: string; name: string; extension: string; size: number; job_id: string;
  status: "queued" | "running" | "completed" | "failed"; progress: number; error: string | null;
};
export type Citation = {
  id: number; document_id: string; chunk_id: string; name: string;
  page: number | null; section: string | null; excerpt: string;
};
export type Message = {
  id: string; role: "user" | "assistant"; content: string; citations: Citation[]; trace: string[];
};
export type Preview = { name: string; document_id: string; passages: { id: string; page: number | null; section: string | null; text: string }[] };
export type EvalRun = { name: string; precision_at_3: number; recall_at_3: number; mrr: number; latency_ms: number };
export type Evaluation = { runs: EvalRun[]; cases?: number; embedding?: string; reranker?: string };
type Session = { access_token: string; user: Account };

let token = "";
let refreshInFlight: Promise<Session> | undefined;

async function parseError(response: Response) {
  const data = await response.json().catch(() => null);
  return new Error(data?.fields?.[0]?.message ?? data?.detail ?? `Request failed (${response.status}).`);
}

export async function authorize(action: string, body?: { email: string; password: string }) {
  const response = await fetch(`/api/auth/${action}`, {
    method: "POST", headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!response.ok) throw await parseError(response);
  const session: Session = await response.json();
  token = session.access_token;
  return session;
}

export function refresh() {
  refreshInFlight ??= authorize("refresh").finally(() => { refreshInFlight = undefined; });
  return refreshInFlight;
}

export async function logout() {
  const response = await fetch("/api/auth/logout", { method: "POST" });
  if (!response.ok) throw await parseError(response);
  token = "";
}

export async function request(path: string, options: RequestInit = {}) {
  const send = () => {
    const headers = new Headers(options.headers);
    headers.set("Authorization", `Bearer ${token}`);
    return fetch(`/api${path}`, { ...options, headers });
  };
  let response = await send();
  if (response.status === 401) {
    try { await refresh(); } catch (error) {
      window.dispatchEvent(new Event("documind-session-expired"));
      throw error;
    }
    response = await send();
  }
  if (!response.ok) throw await parseError(response);
  return response;
}

export async function get<T>(path: string): Promise<T> {
  return (await request(path)).json();
}

export async function mutate<T>(path: string, method: string, body?: object): Promise<T> {
  const response = await request(path, {
    method,
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  return response.status === 204 ? undefined as T : response.json();
}

export async function download(path: string, filename: string) {
  const response = await request(path);
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export async function streamAnswer(path: string, body: object, signal: AbortSignal,
                                   consume: (event: string, data: unknown) => void) {
  const response = await request(path, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body), signal,
  });
  const reader = response.body?.getReader();
  if (!reader) throw new Error("A response stream could not be opened.");
  let buffered = "";
  let completed = false;
  const decoder = new TextDecoder();
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffered += decoder.decode(value, { stream: true });
      let separator = buffered.indexOf("\n\n");
      while (separator >= 0) {
        const lines = buffered.slice(0, separator).split("\n");
        buffered = buffered.slice(separator + 2);
        const event = lines.find(line => line.startsWith("event: "))?.slice(7);
        const data = lines.find(line => line.startsWith("data: "))?.slice(6);
        if (event && data) {
          const value: unknown = JSON.parse(data);
          if (event === "failure") throw new Error(String(value));
          consume(event, value);
          completed ||= event === "done";
        }
        separator = buffered.indexOf("\n\n");
      }
    }
    if (!completed) throw new Error("The answer stream ended before completion.");
  } finally {
    await reader.cancel().catch(() => undefined);
  }
}
