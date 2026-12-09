import { useCallback, useEffect, useState } from "react";
import { fetchDocumentContent } from "../api/documents";
import { listSharedWithMe } from "../api/sharing";
import DocumentPreviewModal from "../components/DocumentPreviewModal";
import { EmptyVaultIllustration, FileTypeIcon } from "../components/VaultIllustrations";
import {
  extractApiError,
  formatBytes,
  formatDate,
  formatMimeLabel,
} from "../utils/formatters";

export default function SharedWithMePage() {
  const [items, setItems] = useState([]);
  const [count, setCount] = useState(0);
  const [page, setPage] = useState(1);
  const [hasNext, setHasNext] = useState(false);
  const [hasPrev, setHasPrev] = useState(false);
  const [loading, setLoading] = useState(true);
  const [busyDocId, setBusyDocId] = useState(null);
  const [error, setError] = useState("");
  const [previewDoc, setPreviewDoc] = useState(null);
  const [previewBlob, setPreviewBlob] = useState(null);

  const loadShared = useCallback(async (targetPage = 1) => {
    setLoading(true);
    try {
      const data = await listSharedWithMe({ page: targetPage, pageSize: 10 });
      setItems(data.results || []);
      setCount(data.count || 0);
      setHasNext(Boolean(data.next));
      setHasPrev(Boolean(data.previous));
      setPage(targetPage);
    } catch (err) {
      setError(extractApiError(err, "Unable to load shared documents."));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadShared(1);
  }, [loadShared]);

  async function handleView(doc) {
    setError("");
    setBusyDocId(doc.id);
    try {
      const response = await fetchDocumentContent(doc.id, { download: false });
      setPreviewDoc(doc);
      setPreviewBlob(response.data);
    } catch (err) {
      if (err?.response?.status === 404 || err?.response?.status === 403) {
        setError(extractApiError(err, "Access denied or share revoked. Refreshing shared documents..."));
        await loadShared(page);
      } else {
        setError(extractApiError(err, "Unable to open shared document."));
      }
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
      if (err?.response?.status === 404 || err?.response?.status === 403) {
        setError(extractApiError(err, "Access denied or share revoked. Refreshing shared documents..."));
        await loadShared(page);
      } else {
        setError(extractApiError(err, "Unable to download shared document."));
      }
    } finally {
      setBusyDocId(null);
    }
  }

  return (
    <div className="page-shell">
      <section className="cream-panel">
        <div className="library-header">
          <div>
            <span className="pill-badge badge-cream">Vaultora • Authorized Recipient Access</span>
            <h1 style={{ marginTop: "0.65rem" }}>
              Shared <em className="accent-italic">With Me</em>
            </h1>
            <p className="muted-text">
              Documents shared with your account. Permissions are verified server-side on every request.
            </p>
          </div>
          <div className="header-right-actions">
            <span className="pill-badge badge-plum">
              {count} {count === 1 ? "document" : "documents"}
            </span>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => loadShared(page)}
              disabled={loading}
            >
              Refresh
            </button>
          </div>
        </div>

        {error && (
          <div className="alert alert-error" role="alert">
            {error}
          </div>
        )}

        {loading ? (
          <p className="muted-text" style={{ marginTop: "1.5rem" }}>Loading shared documents...</p>
        ) : items.length === 0 ? (
          <div className="empty-vault">
            <EmptyVaultIllustration />
            <h3>No documents shared with you</h3>
            <p className="muted-text" style={{ maxWidth: 420, margin: "0 auto" }}>
              When another Vaultora owner shares a document with your email address, it appears here with your granted permission.
            </p>
          </div>
        ) : (
          <>
            <div className="table-responsive">
              <table className="doc-table">
                <thead>
                  <tr>
                    <th>Document</th>
                    <th>Owner</th>
                    <th>Type</th>
                    <th>Size</th>
                    <th>Permission</th>
                    <th>Date Shared</th>
                    <th className="actions-col">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((doc) => {
                    const isBusy = busyDocId === doc.id;
                    return (
                      <tr key={doc.share_id}>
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
                          <div>
                            <strong style={{ display: "block", fontSize: "0.9rem" }}>{doc.shared_by_name}</strong>
                            <span className="muted-text small-text">{doc.shared_by_email}</span>
                          </div>
                        </td>
                        <td>
                          <span className="pill-badge badge-cream">{formatMimeLabel(doc.mime_type)}</span>
                        </td>
                        <td>{formatBytes(doc.file_size)}</td>
                        <td>
                          <span
                            className={`perm-badge ${
                              doc.permission === "DOWNLOAD" ? "perm-download" : "perm-view"
                            }`}
                          >
                            {doc.permission}
                          </span>
                        </td>
                        <td className="small-text">{formatDate(doc.shared_at)}</td>
                        <td className="actions-col">
                          <div className="doc-actions">
                            {doc.can_preview_inline ? (
                              <button
                                type="button"
                                className="btn btn-secondary btn-sm"
                                onClick={() => handleView(doc)}
                                disabled={isBusy}
                              >
                                {isBusy ? "Loading..." : "View"}
                              </button>
                            ) : (
                              !doc.can_download && (
                                <span className="perm-badge perm-unavailable">
                                  Preview unavailable
                                </span>
                              )
                            )}
                            {doc.can_download && (
                              <button
                                type="button"
                                className="btn btn-primary btn-sm"
                                onClick={() => handleDownload(doc)}
                                disabled={isBusy}
                              >
                                Download
                              </button>
                            )}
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
                  onClick={() => loadShared(page - 1)}
                  disabled={!hasPrev || loading}
                >
                  Previous
                </button>
                <span className="muted-text small-text">Page {page}</span>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => loadShared(page + 1)}
                  disabled={!hasNext || loading}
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
        canDownload={Boolean(previewDoc?.can_download)}
        onClose={() => {
          setPreviewDoc(null);
          setPreviewBlob(null);
        }}
        onDownload={handleDownload}
      />
    </div>
  );
}
