import apiClient, { ensureCsrfToken } from "./client";

export async function listDocumentShares(documentId) {
  const response = await apiClient.get(`/documents/${documentId}/shares/`);
  return response.data;
}

export async function createDocumentShare(documentId, { recipient_email, permission }) {
  await ensureCsrfToken();
  const response = await apiClient.post(`/documents/${documentId}/shares/`, {
    recipient_email,
    permission,
  });
  return response.data;
}

export async function updateSharePermission(shareId, permission) {
  await ensureCsrfToken();
  const response = await apiClient.patch(`/shares/${shareId}/`, { permission });
  return response.data;
}

export async function revokeShare(shareId) {
  await ensureCsrfToken();
  const response = await apiClient.delete(`/shares/${shareId}/`);
  return response.data;
}

export async function listSharedWithMe({ page = 1, pageSize = 10 } = {}) {
  const response = await apiClient.get("/documents/shared-with-me/", {
    params: { page, page_size: pageSize },
  });
  return response.data;
}
