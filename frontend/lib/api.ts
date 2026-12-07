export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"

export function getToken(): string | null {
  if (typeof window === "undefined") return null
  try { return localStorage.getItem("ba_token") } catch { return null }
}

export function setToken(token: string): void {
  try { localStorage.setItem("ba_token", token) } catch {}
}

export function clearToken(): void {
  try { localStorage.removeItem("ba_token") } catch {}
}

export function apiFetch(path: string, init: RequestInit = {}) {
  const token = getToken()
  const headers: Record<string, string> = {
    ...(init.headers as Record<string, string> ?? {}),
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  }
  return fetch(`${API_URL}${path}`, { ...init, credentials: "include", headers })
}