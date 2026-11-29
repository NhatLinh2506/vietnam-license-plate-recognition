export const API_BASE = "http://127.0.0.1:8000";

const TOKEN_KEY = "lp_ai_token";
const ROLE_KEY = "lp_ai_role";

export function getToken() {
  return sessionStorage.getItem(TOKEN_KEY);
}

export function getRole() {
  return sessionStorage.getItem(ROLE_KEY);
}

export function saveAuth(data) {
  sessionStorage.setItem(TOKEN_KEY, data.access_token);

  sessionStorage.setItem(ROLE_KEY, data.role);
}

export function clearAuth() {
  sessionStorage.removeItem(TOKEN_KEY);
  sessionStorage.removeItem(ROLE_KEY);
}

// Gọi API có kèm JWT
export async function apiFetch(path, options = {}) {
  const token = getToken();

  const headers = new Headers(options.headers || {});

  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  // Token hết hạn hoặc không hợp lệ
  if (response.status === 401 && !options.signal?.aborted && token && getToken() === token) {
    clearAuth();

    window.dispatchEvent(new Event("auth-expired"));
  }

  return response;
}

export async function readJson(response, fallback) {
  if (response.status === 204) return null;

  const data = await response.json().catch(() => null);
  if (response.ok && data !== null) return data;

  throw new Error(apiErrorDetail(data?.detail) || fallback);
}

export function apiErrorDetail(detail) {
  return Array.isArray(detail)
    ? detail.map((item) => item.msg?.replace(/^Value error,\s*/, "")).filter(Boolean).join(" · ")
    : typeof detail === "string" ? detail : "";
}

export function errorMessage(error, fallback) {
  if (error instanceof TypeError) return "Không thể kết nối máy chủ. Vui lòng thử lại.";
  return error?.message || fallback;
}
