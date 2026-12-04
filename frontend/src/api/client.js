import axios from "axios";

let inMemoryCsrfToken = null;

function readCookie(name) {
  if (typeof document === "undefined" || !document.cookie) {
    return null;
  }
  const match = document.cookie
    .split("; ")
    .find((row) => row.startsWith(`${name}=`));
  return match ? decodeURIComponent(match.split("=").slice(1).join("=")) : null;
}

const apiClient = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || "/api",
  withCredentials: true,
  xsrfCookieName: "csrftoken",
  xsrfHeaderName: "X-CSRFToken",
  headers: {
    "Content-Type": "application/json",
  },
});

export async function refreshCsrfToken() {
  const response = await apiClient.get("/auth/csrf/");
  inMemoryCsrfToken = response.data?.csrfToken || readCookie("csrftoken");
  return inMemoryCsrfToken;
}

export async function ensureCsrfToken() {
  if (inMemoryCsrfToken) {
    return inMemoryCsrfToken;
  }
  const cookieToken = readCookie("csrftoken");
  if (cookieToken) {
    inMemoryCsrfToken = cookieToken;
    return cookieToken;
  }
  return refreshCsrfToken();
}

apiClient.interceptors.request.use(async (config) => {
  const method = (config.method || "get").toLowerCase();
  if (["post", "put", "patch", "delete"].includes(method)) {
    const token = inMemoryCsrfToken || readCookie("csrftoken") || (await refreshCsrfToken());
    if (token) {
      config.headers["X-CSRFToken"] = token;
    }
  }
  return config;
});

export default apiClient;
