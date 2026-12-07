export function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function formatMimeLabel(mime) {
  const labels = {
    "application/pdf": "PDF",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "DOCX",
    "text/plain": "TXT",
    "image/png": "PNG",
    "image/jpeg": "JPEG",
  };
  return labels[mime] || mime;
}

export function formatDate(isoString) {
  return new Date(isoString).toLocaleString();
}

export function extractApiError(err, fallback) {
  const data = err?.response?.data;
  if (!data) return fallback;
  if (typeof data.detail === "string") return data.detail;
  for (const key of ["file", "title", "recipient_email", "permission"]) {
    if (Array.isArray(data[key])) {
      return data[key].join(" ");
    }
  }
  return fallback;
}
