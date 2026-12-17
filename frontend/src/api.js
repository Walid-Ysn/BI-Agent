const DEFAULT_API_URL = "http://localhost:8000";

export const API_URL = (import.meta.env.VITE_API_URL || DEFAULT_API_URL).replace(/\/+$/, "");

export class ApiError extends Error {
  constructor(kind, message, detail = null, status = null) {
    super(message);
    this.name = "ApiError";
    this.kind = kind;
    this.detail = detail;
    this.status = status;
  }
}

async function fetchWithTimeout(url, options, timeoutMs) {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(url, { ...options, signal: controller.signal });
  } catch (error) {
    if (error.name === "AbortError") {
      throw new ApiError(
        "timeout",
        "Le délai d’attente est dépassé. Réessayez ou vérifiez Ollama.",
      );
    }
    throw new ApiError("network", error.message || "Erreur réseau");
  } finally {
    window.clearTimeout(timer);
  }
}

async function readErrorDetail(response) {
  let raw = "";
  try {
    raw = await response.text();
  } catch {
    raw = "";
  }
  if (!raw) {
    return response.statusText || `Erreur HTTP ${response.status}`;
  }
  try {
    const payload = JSON.parse(raw);
    if (payload && typeof payload === "object" && "detail" in payload) {
      return String(payload.detail);
    }
    return raw;
  } catch {
    return raw;
  }
}

export async function checkHealth() {
  const response = await fetchWithTimeout(
    `${API_URL}/health`,
    { method: "GET", headers: { Accept: "application/json" } },
    5000,
  );
  if (!response.ok) {
    throw new ApiError(
      "http",
      "Vérification de connexion refusée.",
      await readErrorDetail(response),
      response.status,
    );
  }
  return response.json();
}

async function requestJson(url, options = {}, timeoutMs = 10000) {
  const response = await fetchWithTimeout(url, options, timeoutMs);
  if (!response.ok) {
    throw new ApiError(
      "http",
      "Requête refusée.",
      await readErrorDetail(response),
      response.status,
    );
  }
  try {
    return await response.json();
  } catch {
    throw new ApiError("http", "Réponse invalide.", "Réponse illisible de l’API.", response.status);
  }
}

export async function listConversations() {
  return requestJson(`${API_URL}/api/conversations`, {
    method: "GET",
    headers: { Accept: "application/json" },
  });
}

export async function createConversation(title) {
  return requestJson(`${API_URL}/api/conversations`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    body: JSON.stringify({ title }),
  });
}

export async function getConversation(conversationId) {
  return requestJson(`${API_URL}/api/conversations/${encodeURIComponent(conversationId)}`, {
    method: "GET",
    headers: { Accept: "application/json" },
  });
}

export async function askConversation(conversationId, question) {
  return requestJson(
    `${API_URL}/api/conversations/${encodeURIComponent(conversationId)}/ask`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ question }),
    },
    100000,
  );
}

export async function askQuestion(question) {
  const response = await fetchWithTimeout(
    `${API_URL}/api/ask`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
      },
      body: JSON.stringify({ question }),
    },
    100000,
  );
  if (!response.ok) {
    throw new ApiError(
      "http",
      "Requête refusée.",
      await readErrorDetail(response),
      response.status,
    );
  }
  try {
    return await response.json();
  } catch {
    throw new ApiError(
      "http",
      "Réponse invalide.",
      "Réponse illisible de l’API.",
      response.status,
    );
  }
}
