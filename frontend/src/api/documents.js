import apiClient, { ensureCsrfToken } from "./client";

export async function listDocuments({ page = 1, pageSize = 10 } = {}) {
  const response = await apiClient.get("/documents/", {
    params: { page, page_size: pageSize },
  });
  return response.data;
}

export async function uploadDocument({ file, title, onProgress }) {
  await ensureCsrfToken();
  const formData = new FormData();
  formData.append("file", file);
  if (title && title.trim()) {
    formData.append("title", title.trim());
  }

  const response = await apiClient.post("/documents/upload/", formData, {
    headers: {
      "Content-Type": "multipart/form-data",
    },
    onUploadProgress: (progressEvent) => {
      if (onProgress && progressEvent.total) {
        const percent = Math.round((progressEvent.loaded * 100) / progressEvent.total);
        onProgress(percent);
      }
    },
  });
  return response.data;
}

export async function fetchDocumentContent(documentId, { download = false } = {}) {
  const endpoint = download
    ? `/documents/${documentId}/download/`
    : `/documents/${documentId}/content/`;
  const response = await apiClient.get(endpoint, {
    params: download ? undefined : { disposition: "inline" },
    responseType: "blob",
  });
  return response;
}

export async function deleteDocument(documentId) {
  await ensureCsrfToken();
  await apiClient.delete(`/documents/${documentId}/`);
}
