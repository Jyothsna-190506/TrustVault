import apiClient, { ensureCsrfToken, refreshCsrfToken } from "./client";

export async function registerUser(payload) {
  await ensureCsrfToken();
  const response = await apiClient.post("/auth/register/", payload);
  await refreshCsrfToken();
  return response.data;
}

export async function loginUser(payload) {
  await ensureCsrfToken();
  const response = await apiClient.post("/auth/login/", payload);
  await refreshCsrfToken();
  return response.data;
}

export async function logoutUser() {
  await ensureCsrfToken();
  const response = await apiClient.post("/auth/logout/");
  await refreshCsrfToken();
  return response.data;
}

export async function getCurrentUser() {
  const response = await apiClient.get("/auth/me/");
  return response.data;
}

export async function updateProfile(payload) {
  await ensureCsrfToken();
  const response = await apiClient.patch("/auth/me/", payload);
  return response.data;
}
