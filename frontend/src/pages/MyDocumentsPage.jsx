import { useCallback, useEffect, useMemo, useState } from "react";
import {
  deleteDocument,
  fetchDocumentContent,
  listDocuments,
} from "../api/documents";
import DocumentPreviewModal from "../components/DocumentPreviewModal";
import ShareDocumentModal from "../components/ShareDocumentModal";
import UploadDocumentModal from "../components/UploadDocumentModal";
import {
  EmptyVaultIllustration,
  FileTypeIcon,
  SecurityLockBanner,
} from "../components/VaultIllustrations";
import {
  extractApiError,
  formatBytes,
  formatDate,
  formatMimeLabel,
} from "../utils/formatters";

export default function MyDocumentsPage() {
  const [documents, setDocuments] = useState([]);
  const [count, setCount] = useState(0);
  const [page, setPage] = useState(1);
  const [hasNext, setHasNext] = useState(false);
  const [hasPrev, setHasPrev] = useState(false);
  const [loadingList, setLoadingList] = useState(true);

  const [searchQuery, setSearchQuery] = useState("");
  const [sortBy, setSortBy] = useState("newest");
  const [viewMode, setViewMode] = useState("grid");

  const [error, setError] = useState("");
  const [lockMessage, setLockMessage] = useState("");

  const [busyDocId, setBusyDocId] = useState(null);
  const [uploadOpen, setUploadOpen] = useState(false);
  const [previewDoc, setPreviewDoc] = useState(null);
  const [previewBlob, setPreviewBlob] = useState(null);
  const [shareDoc, setShareDoc] = useState(null);
  const [confirmDeleteDoc, setConfirmDeleteDoc] = useState(null);
  const [deleting, setDeleting] = useState(false);

  const loadDocuments = useCallback(async (targetPage = 1) => {
    setLoadingList(true);
    try {
      const data = await listDocuments({ page: targetPage, pageSize: 12 });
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

  const filteredDocuments = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    const filtered = q
      ? documents.filter(
          (doc) =>
            doc.title.toLowerCase().includes(q) ||
            doc.original_filename.toLowerCase().includes(q)
        )
      : [...documents];

    filtered.sort((a, b) => {
      if (sortBy === "oldest") return new Date(a.created_at) - new Date(b.created_at);
      if (sortBy === "name") return a.title.localeCompare(b.title);
      if (sortBy === "size") return b.file_size - a.file_size;
      return new Date(b.created_at) - new Date(a.created_at);
    });

    return filtered;
  }, [documents, searchQuery, sortBy]);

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
    setLockMessage("");
    try {
      await deleteDocument(confirmDeleteDoc.id);
      const deletedTitle = confirmDeleteDoc.title;
      setConfirmDeleteDoc(null);
      setLockMessage(`"${deletedTitle}" was permanently removed from private storage.`);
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
    <div className="page-shell">
      <section className="cream-panel">
        <div className="library-header">
          <div>
            <span className="pill-badge badge-cream">Vaultora • Private Document Library</span>
            <h1 style={{ marginTop: "0.65rem" }}>
              My <em className="accent-italic">Documents</em>
            </h1>
            <p className="muted-text">
              Upload, inspect, share, and manage private files stored in your encrypted vault.
            </p>
          </div>
          <div className="header-right-actions">
            <span className="pill-badge badge-plum">
              {count} {count === 1 ? "document" : "documents"}
            </span>
            <button type="button" className="btn btn-primary" onClick={() => setUploadOpen(true)}>
              + Upload Document
            </button>
          </div>
        </div>

        <SecurityLockBanner message={lockMessage} />
        {error && (
          <div className="alert alert-error" role="alert">
            {error}
          </div>
        )}

        <div className="library-toolbar">
          <div className="toolbar-controls">
            <input
              type="search"
              className="toolbar-input toolbar-search"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search documents..."
              aria-label="Search owned documents"
            />
            <select
              className="toolbar-select"
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value)}
              aria-label="Sort documents"
            >
              <option value="newest">Newest first</option>
              <option value="oldest">Oldest first</option>
              <option value="name">Name (A–Z)</option>
              <option value="size">Largest file</option>
            </select>
          </div>

          <div className="view-toggle" role="group" aria-label="View layout">
            <button
              type="button"
              className={`view-toggle-btn ${viewMode === "grid" ? "active" : ""}`}
              onClick={() => setViewMode("grid")}
            >
              Grid
            </button>
            <button
              type="button"
              className={`view-toggle-btn ${viewMode === "list" ? "active" : ""}`}
              onClick={() => setViewMode("list")}
            >
              List
            </button>
          </div>
        </div>

        {loadingList ? (
          <p className="muted-text" style={{ marginTop: "1.5rem" }}>Loading your documents...</p>
        ) : filteredDocuments.length === 0 ? (
          <div className="empty-vault">
            <EmptyVaultIllustration />
            <h3>{documents.length === 0 ? "Your vault is empty" : "No matching documents"}</h3>
            <p className="muted-text" style={{ maxWidth: 420, margin: "0 auto 1.25rem" }}>
              {documents.length === 0
                ? "Upload your first private PDF, DOCX, TXT, PNG, or JPEG file. All access is verified server-side."
                : "Try clearing your search filter to see all uploaded documents."}
            </p>
            {documents.length === 0 && (
              <button type="button" className="btn btn-primary" onClick={() => setUploadOpen(true)}>
                Upload First Document
              </button>
            )}
          </div>
        ) : viewMode === "grid" ? (
          <div className="doc-cards-grid">
            {filteredDocuments.map((doc) => {
              const isBusy = busyDocId === doc.id;
              return (
                <article key={doc.id} className="doc-card">
                  <div>
                    <div className="doc-card-top">
                      <FileTypeIcon mimeType={doc.mime_type} />
                      <span className="pill-badge badge-cream">
                        {doc.active_share_count ? `Shared (${doc.active_share_count})` : "Private"}
                      </span>
                    </div>
                    <h3 style={{ margin: "0.85rem 0 0.25rem", fontSize: "1.15rem", wordBreak: "break-word" }}>
                      {doc.title}
                    </h3>
                    <p className="muted-text small-text" style={{ wordBreak: "break-word" }}>
                      {doc.original_filename}
                    </p>
                    <div className="doc-card-meta" style={{ marginTop: "0.75rem" }}>
                      <span>{formatMimeLabel(doc.mime_type)}</span>
                      <span>{formatBytes(doc.file_size)}</span>
                      <span>{formatDate(doc.created_at)}</span>
                    </div>
                  </div>

                  <div className="doc-card-actions">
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
                      className="btn btn-plum btn-sm"
                      onClick={() => setShareDoc(doc)}
                      disabled={isBusy}
                    >
                      Share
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
                </article>
              );
            })}
          </div>
        ) : (
          <div className="table-responsive">
            <table className="doc-table">
              <thead>
                <tr>
                  <th>Document</th>
                  <th>Type</th>
                  <th>Size</th>
                  <th>Sharing</th>
                  <th>Uploaded</th>
                  <th>SHA-256</th>
                  <th className="actions-col">Actions</th>
                </tr>
              </thead>
              <tbody>
                {filteredDocuments.map((doc) => {
                  const isBusy = busyDocId === doc.id;
                  return (
                    <tr key={doc.id}>
                      <td>
                        <div className="doc-name-cell">
                          <FileTypeIcon mimeType={doc.mime_type} />
                          <div>
                            <strong style={{ display: "block" }}>{doc.title}</strong>
                            <span className="muted-text small-text">{doc.original_filename}</span>
                          </div>
                        </div>
                      </td>
                      <td>
                        <span className="pill-badge badge-cream">{formatMimeLabel(doc.mime_type)}</span>
                      </td>
                      <td>{formatBytes(doc.file_size)}</td>
                      <td>
                        <span className="pill-badge badge-cream">
                          {doc.active_share_count ? `Shared (${doc.active_share_count})` : "Private"}
                        </span>
                      </td>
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
                            className="btn btn-plum btn-sm"
                            onClick={() => setShareDoc(doc)}
                            disabled={isBusy}
                          >
                            Share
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
        )}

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
      </section>

      <UploadDocumentModal
        open={uploadOpen}
        onClose={() => setUploadOpen(false)}
        onUploaded={(created) => {
          setLockMessage(`"${created.title}" validated and secured in your Vaultora vault.`);
          loadDocuments(1);
        }}
      />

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
            <p className="muted-text" style={{ marginTop: "0.5rem" }}>
              Are you sure you want to permanently delete <strong>{confirmDeleteDoc.title}</strong>?
              This removes the object from private storage and revokes all active shares.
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
