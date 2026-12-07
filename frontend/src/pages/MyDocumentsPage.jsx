import { useCallback, useEffect, useRef, useState } from "react";
import {
  deleteDocument,
  fetchDocumentContent,
  listDocuments,
  uploadDocument,
} from "../api/documents";
import DocumentPreviewModal from "../components/DocumentPreviewModal";
import ShareDocumentModal from "../components/ShareDocumentModal";
import {
  extractApiError,
  formatBytes,
  formatDate,
  formatMimeLabel,
} from "../utils/formatters";

const MAX_SIZE_BYTES = 25 * 1024 * 1024;
const ALLOWED_EXTENSIONS = [".pdf", ".docx", ".txt", ".png", ".jpg", ".jpeg"];

function validateFileClientSide(file) {
  if (!file) return "Please choose a file to upload.";
  if (file.size === 0) return "Empty files cannot be uploaded.";
  if (file.size > MAX_SIZE_BYTES) {
    return "File exceeds the 25 MB maximum upload limit.";
  }
  const lowerName = file.name.toLowerCase();
  const hasAllowedExt = ALLOWED_EXTENSIONS.some((ext) => lowerName.endsWith(ext));
  if (!hasAllowedExt) {
    return "Unsupported file format. Allowed: PDF, DOCX, TXT, PNG, JPG, JPEG.";
  }
  return "";
}

export default function MyDocumentsPage() {
  const fileInputRef = useRef(null);

  const [documents, setDocuments] = useState([]);
  const [count, setCount] = useState(0);
  const [page, setPage] = useState(1);
  const [hasNext, setHasNext] = useState(false);
  const [hasPrev, setHasPrev] = useState(false);
  const [loadingList, setLoadingList] = useState(true);

  const [selectedFile, setSelectedFile] = useState(null);
  const [title, setTitle] = useState("");
  const [dragActive, setDragActive] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);

  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const [busyDocId, setBusyDocId] = useState(null);
  const [previewDoc, setPreviewDoc] = useState(null);
  const [previewBlob, setPreviewBlob] = useState(null);
  const [shareDoc, setShareDoc] = useState(null);
  const [confirmDeleteDoc, setConfirmDeleteDoc] = useState(null);
  const [deleting, setDeleting] = useState(false);

  const loadDocuments = useCallback(async (targetPage = 1) => {
    setLoadingList(true);
    try {
      const data = await listDocuments({ page: targetPage, pageSize: 10 });
      setDocuments(data.results || []);
      setCount(data.count || 0);
      setHasNext(Boolean(data.next));
      setHasPrev(Boolean(data.previous));
      setPage(targetPage);
    } catch (err) {
      setError(extractApiError(err, "Unable to load your documents."));
    } finally {
      setLoadingList(false);
    }
  }, []);

  useEffect(() => {
    loadDocuments(1);
  }, [loadDocuments]);

  function handleFileSelection(file) {
    setError("");
    setSuccess("");
    if (!file) {
      setSelectedFile(null);
      return;
    }
    const validationError = validateFileClientSide(file);
    if (validationError) {
      setSelectedFile(null);
      setError(validationError);
      return;
    }
    setSelectedFile(file);
    if (!title.trim()) {
      setTitle(file.name);
    }
  }

  function handleDragOver(event) {
    event.preventDefault();
    setDragActive(true);
  }

  function handleDragLeave(event) {
    event.preventDefault();
    setDragActive(false);
  }

  function handleDrop(event) {
    event.preventDefault();
    setDragActive(false);
    const droppedFile = event.dataTransfer?.files?.[0];
    if (droppedFile) {
      handleFileSelection(droppedFile);
    }
  }

  async function handleUploadSubmit(event) {
    event.preventDefault();
    setError("");
    setSuccess("");

    const validationError = validateFileClientSide(selectedFile);
    if (validationError) {
      setError(validationError);
      return;
    }

    setUploading(true);
    setUploadProgress(0);
    try {
      const created = await uploadDocument({
        file: selectedFile,
        title,
        onProgress: setUploadProgress,
      });
      setSuccess(`"${created.title}" uploaded securely to your private vault.`);
      setSelectedFile(null);
      setTitle("");
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
      await loadDocuments(1);
    } catch (err) {
      setError(extractApiError(err, "Upload failed. Please check the file and try again."));
    } finally {
      setUploading(false);
      setUploadProgress(0);
    }
  }

  async function handleView(doc) {
    setError("");
    setBusyDocId(doc.id);
    try {
      const response = await fetchDocumentContent(doc.id, { download: false });
      setPreviewDoc(doc);
      setPreviewBlob(response.data);
    } catch (err) {
      setError(extractApiError(err, "Unable to open document preview."));
    } finally {
      setBusyDocId(null);
    }
  }

  async function handleDownload(doc) {
    setError("");
    setBusyDocId(doc.id);
    try {
      const response = await fetchDocumentContent(doc.id, { download: true });
      const blobUrl = URL.createObjectURL(response.data);
      const link = document.createElement("a");
      link.href = blobUrl;
      link.download = doc.original_filename || "document";
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(blobUrl);
    } catch (err) {
      setError(extractApiError(err, "Unable to download document."));
    } finally {
      setBusyDocId(null);
    }
  }

  async function handleConfirmDelete() {
    if (!confirmDeleteDoc) return;
    setDeleting(true);
    setError("");
    setSuccess("");
    try {
      await deleteDocument(confirmDeleteDoc.id);
      const deletedTitle = confirmDeleteDoc.title;
      setConfirmDeleteDoc(null);
      setSuccess(`"${deletedTitle}" was permanently deleted.`);
      const nextPage = documents.length === 1 && page > 1 ? page - 1 : page;
      await loadDocuments(nextPage);
    } catch (err) {
      setError(extractApiError(err, "Unable to delete document."));
      setConfirmDeleteDoc(null);
    } finally {
      setDeleting(false);
    }
  }

  return (
    <div className="vault-layout">
      <section className="status-card">
        <div className="section-header">
          <div>
            <h1>My Documents</h1>
            <p className="muted-text">
              Upload, inspect, download, and manage private files stored in your encrypted vault.
            </p>
          </div>
          <span className="count-badge">{count} {count === 1 ? "document" : "documents"}</span>
        </div>

        {success && <div className="alert alert-success">{success}</div>}
        {error && (
          <div className="alert alert-error" role="alert">
            {error}
          </div>
        )}

        <form onSubmit={handleUploadSubmit} className="upload-panel">
          <div
            className={`dropzone ${dragActive ? "dropzone-active" : ""}`}
            onDragOver={handleDragOver}
            onDragLeave={handleDragLeave}
            onDrop={handleDrop}
            onClick={() => !uploading && fileInputRef.current?.click()}
            role="button"
            tabIndex={0}
            onKeyDown={(e) => {
              if ((e.key === "Enter" || e.key === " ") && !uploading) {
                e.preventDefault();
                fileInputRef.current?.click();
              }
            }}
          >
            <input
              ref={fileInputRef}
              type="file"
              className="sr-only"
              accept=".pdf,.docx,.txt,.png,.jpg,.jpeg"
              onChange={(e) => handleFileSelection(e.target.files?.[0] || null)}
              disabled={uploading}
            />
            {selectedFile ? (
              <div className="dropzone-selected">
                <strong>{selectedFile.name}</strong>
                <span className="muted-text small-text">
                  {formatBytes(selectedFile.size)} — Click or drop another file to replace
                </span>
              </div>
            ) : (
              <div>
                <strong>Drag and drop a document here, or click to browse</strong>
                <p className="muted-text small-text">
                  Supported formats: PDF, DOCX, TXT, PNG, JPG/JPEG (max 25 MB)
                </p>
              </div>
            )}
          </div>

          <div className="upload-controls">
            <div className="form-field upload-title-field">
              <label htmlFor="document-title">Document title (optional)</label>
              <input
                id="document-title"
                type="text"
                maxLength={255}
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="Defaults to sanitized filename"
                disabled={uploading}
              />
            </div>

            <button
              type="submit"
              className="btn btn-primary upload-submit-btn"
              disabled={uploading || !selectedFile}
            >
              {uploading ? `Uploading (${uploadProgress}%)` : "Upload Document"}
            </button>
          </div>

          {uploading && (
            <div className="progress-track" aria-label="Upload progress">
              <div className="progress-fill" style={{ width: `${uploadProgress}%` }} />
            </div>
          )}
        </form>
      </section>

      <section className="status-card">
        <h2 className="subsection-title">Stored Documents</h2>

        {loadingList ? (
          <p className="muted-text">Loading your documents...</p>
        ) : documents.length === 0 ? (
          <div className="empty-vault">
            <h3>Your vault is empty</h3>
            <p className="muted-text">
              Upload your first private document above. All files remain private and access is strictly verified server-side.
            </p>
          </div>
        ) : (
          <>
            <div className="table-responsive">
              <table className="doc-table">
                <thead>
                  <tr>
                    <th>Document</th>
                    <th>Type</th>
                    <th>Size</th>
                    <th>Uploaded</th>
                    <th>SHA-256</th>
                    <th className="actions-col">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {documents.map((doc) => {
                    const isBusy = busyDocId === doc.id;
                    return (
                      <tr key={doc.id}>
                        <td>
                          <div className="doc-name-cell">
                            <strong>{doc.title}</strong>
                            <span className="muted-text small-text">{doc.original_filename}</span>
                          </div>
                        </td>
                        <td>
                          <span className="type-badge">{formatMimeLabel(doc.mime_type)}</span>
                        </td>
                        <td>{formatBytes(doc.file_size)}</td>
                        <td className="small-text">{formatDate(doc.created_at)}</td>
                        <td>
                          <code className="hash-preview" title={doc.sha256_hash}>
                            {doc.sha256_hash.slice(0, 12)}...
                          </code>
                        </td>
                        <td className="actions-col">
                          <div className="doc-actions">
                            {doc.can_preview_inline && (
                              <button
                                type="button"
                                className="btn btn-secondary btn-sm"
                                onClick={() => handleView(doc)}
                                disabled={isBusy}
                              >
                                {isBusy ? "Loading..." : "View"}
                              </button>
                            )}
                            <button
                              type="button"
                              className="btn btn-secondary btn-sm"
                              onClick={() => setShareDoc(doc)}
                              disabled={isBusy}
                            >
                              {doc.active_share_count ? `Share (${doc.active_share_count})` : "Share"}
                            </button>
                            <button
                              type="button"
                              className="btn btn-secondary btn-sm"
                              onClick={() => handleDownload(doc)}
                              disabled={isBusy}
                            >
                              Download
                            </button>
                            <button
                              type="button"
                              className="btn btn-danger btn-sm"
                              onClick={() => setConfirmDeleteDoc(doc)}
                              disabled={isBusy}
                            >
                              Delete
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {(hasPrev || hasNext) && (
              <div className="pagination-bar">
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => loadDocuments(page - 1)}
                  disabled={!hasPrev || loadingList}
                >
                  Previous
                </button>
                <span className="muted-text small-text">Page {page}</span>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => loadDocuments(page + 1)}
                  disabled={!hasNext || loadingList}
                >
                  Next
                </button>
              </div>
            )}
          </>
        )}
      </section>

      <DocumentPreviewModal
        doc={previewDoc}
        blob={previewBlob}
        canDownload
        onClose={() => {
          setPreviewDoc(null);
          setPreviewBlob(null);
        }}
        onDownload={handleDownload}
      />

      <ShareDocumentModal
        doc={shareDoc}
        onClose={() => setShareDoc(null)}
        onSharesChanged={() => loadDocuments(page)}
      />

      {confirmDeleteDoc && (
        <div className="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="delete-title">
          <div className="modal-panel modal-panel-sm">
            <h2 id="delete-title" className="modal-title">
              Delete Document
            </h2>
            <p className="muted-text">
              Are you sure you want to permanently delete <strong>{confirmDeleteDoc.title}</strong>?
              This action removes the file from private storage and cannot be undone.
            </p>
            <div className="modal-actions modal-actions-end">
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => setConfirmDeleteDoc(null)}
                disabled={deleting}
              >
                Cancel
              </button>
              <button
                type="button"
                className="btn btn-danger btn-sm"
                onClick={handleConfirmDelete}
                disabled={deleting}
              >
                {deleting ? "Deleting..." : "Confirm Delete"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
