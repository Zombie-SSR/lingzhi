import { ChatMessage, Emotion, LeaveSessionResponse, Match, Provider, ProvidersResponse, Session } from "./types";

export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "").replace(/\/$/, "");

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...init?.headers },
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.detail || "服务暂时不可用，请稍后再试");
  }
  return response.json();
}

export function getProviders(): Promise<ProvidersResponse> {
  return request("/api/providers");
}

export async function analyze(clientId: string, text: string, provider: Provider): Promise<Emotion> {
  const result = await request<{ emotion: Emotion }>("/api/emotions/analyze", {
    method: "POST",
    body: JSON.stringify({ client_id: clientId, text, provider }),
  });
  return result.emotion;
}

export function match(clientId: string): Promise<Match> {
  return request("/api/matches", {
    method: "POST",
    body: JSON.stringify({ client_id: clientId, mode: "similar" }),
  });
}

export function getSession(sessionId: string, clientId: string): Promise<Session> {
  return request(`/api/sessions/${sessionId}?client_id=${encodeURIComponent(clientId)}`);
}

export function sendMessage(sessionId: string, clientId: string, content: string): Promise<ChatMessage> {
  return request(`/api/sessions/${sessionId}/messages`, {
    method: "POST",
    body: JSON.stringify({ client_id: clientId, content }),
  });
}

export function leaveSession(sessionId: string, clientId: string): Promise<LeaveSessionResponse> {
  return request(`/api/sessions/${sessionId}/leave?client_id=${encodeURIComponent(clientId)}`, {
    method: "POST",
  });
}

export function leaveSessionOnUnload(sessionId: string, clientId: string): void {
  const url = `${API_URL}/api/sessions/${sessionId}/leave?client_id=${encodeURIComponent(clientId)}`;
  if (!navigator.sendBeacon(url)) {
    void fetch(url, { method: "POST", keepalive: true });
  }
}

export function websocketUrl(sessionId: string, clientId: string): string {
  const base = API_URL
    ? API_URL.replace(/^http/, "ws")
    : `${window.location.protocol === "https:" ? "wss:" : "ws:"}//${window.location.host}`;
  return `${base}/api/ws/${sessionId}?client_id=${encodeURIComponent(clientId)}`;
}
