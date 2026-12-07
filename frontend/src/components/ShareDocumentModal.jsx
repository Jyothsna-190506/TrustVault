import { useCallback, useEffect, useState } from "react";
import {
  createDocumentShare,
  listDocumentShares,
  revokeShare,
  updateSharePermission,
} from "../api/sharing";
import { extractApiError, formatDate } from "../utils/formatters";

export default function ShareDocumentModal({ doc, onClose, onSharesChanged }) {
  const [shares, setShares] = useState([]);
  const [loading, setLoading] = useState(true);
  const [recipientEmail, setRecipientEmail] = useState("");
  const [permission, setPermission] = useState("VIEW");
  const [submitting, setSubmitting] = useState(false);
  const [busyShareId, setBusyShareId] = useState(null);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const loadShares = useCallback(async () => {
    if (!doc) return;
    setLoading(true);
    try {
      const data = await listDocumentShares(doc.id);
      setShares(data);
    } catch (err) {
      setError(extractApiError(err, "Unable to load sharing settings."));
    } finally {
      setLoading(false);
    }
  }, [doc]);

  useEffect(() => {
    loadShares();
  }, [loadShares]);

  if (!doc) {
    return null;
  }

  async function handleShareSubmit(event) {
    event.preventDefault();
    setError("");
    setSuccess("");
    if (!recipientEmail.trim()) {
      setError("Please enter a registered user's email address.");
      return;
    }

    setSubmitting(true);
    try {
      const created = await createDocumentShare(doc.id, {
        recipient_email: recipientEmail,
        permission,
      });
      setRecipientEmail("");
      setPermission("VIEW");
      setSuccess(`Shared with ${created.recipient_email} (${created.permission}).`);
      await loadShares();
      onSharesChanged?.();
    } catch (err) {
      setError(extractApiError(err, "Unable to share document."));
    } finally {
      setSubmitting(false);
    }
  }

  async function handlePermissionChange(shareId, nextPermission) {
    setError("");
    setSuccess("");
    setBusyShareId(shareId);
    try {
      const updated = await updateSharePermission(shareId, nextPermission);
      setShares((prev) => prev.map((item) => (item.id === shareId ? updated : item)));
      setSuccess(`Updated permission for ${updated.recipient_email} to ${updated.permission}.`);
    } catch (err) {
      setError(extractApiError(err, "Unable to update permission."));
    } finally {
      setBusyShareId(null);
    }
  }

  async function handleRevoke(share) {
    setError("");
    setSuccess("");
    setBusyShareId(share.id);
    try {
      await revokeShare(share.id);
      setShares((prev) => prev.filter((item) => item.id !== share.id));
      setSuccess(`Access immediately revoked for ${share.recipient_email}.`);
      onSharesChanged?.();
    } catch (err) {
      setError(extractApiError(err, "Unable to revoke share."));
    } finally {
      setBusyShareId(null);
    }
  }

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="share-modal-title">
      <div className="modal-panel modal-panel-md">
        <div className="modal-header">
          <div>
            <h2 id="share-modal-title" className="modal-title">
              Share &ldquo;{doc.title}&rdquo;
            </h2>
            <span className="muted-text small-text">
              Grant VIEW or DOWNLOAD access to registered TrustVault users.
            </span>
          </div>
          <button type="button" className="btn btn-secondary btn-sm" onClick={onClose}>
            Close
          </button>
        </div>

        {success && <div className="alert alert-success">{success}</div>}
        {error && (
          <div className="alert alert-error" role="alert">
            {error}
          </div>
        )}

        <form onSubmit={handleShareSubmit} className="share-form">
          <div className="form-field share-email-field">
            <label htmlFor="share-recipient-email">Recipient email</label>
            <input
              id="share-recipient-email"
              type="email"
              value={recipientEmail}
              onChange={(e) => setRecipientEmail(e.target.value)}
              placeholder="colleague@company.com"
              required
              disabled={submitting}
            />
          </div>

          <div className="form-field share-perm-field">
            <label htmlFor="share-permission">Permission</label>
            <select
              id="share-permission"
              value={permission}
              onChange={(e) => setPermission(e.target.value)}
              disabled={submitting}
            >
              <option value="VIEW">VIEW (view only)</option>
              <option value="DOWNLOAD">DOWNLOAD (view &amp; download)</option>
            </select>
          </div>

          <button type="submit" className="btn btn-primary share-submit-btn" disabled={submitting}>
            {submitting ? "Sharing..." : "Share"}
          </button>
        </form>

        <div className="share-list-section">
          <h3 className="share-list-heading">Active Shared Users ({shares.length})</h3>
          {loading ? (
            <p className="muted-text small-text">Loading active shares...</p>
          ) : shares.length === 0 ? (
            <p className="muted-text small-text">
              This document is private and not shared with anyone.
            </p>
          ) : (
            <ul className="share-list">
              {shares.map((share) => {
                const isBusy = busyShareId === share.id;
                return (
                  <li key={share.id} className="share-list-item">
                    <div className="share-user-info">
                      <strong>{share.recipient_name}</strong>
                      <span className="muted-text small-text">{share.recipient_email}</span>
                      <span className="muted-text small-text">
                        Shared {formatDate(share.created_at)}
                      </span>
                    </div>

                    <div className="share-item-controls">
                      <select
                        aria-label={`Permission for ${share.recipient_email}`}
                        value={share.permission}
                        onChange={(e) => handlePermissionChange(share.id, e.target.value)}
                        disabled={isBusy}
                      >
                        <option value="VIEW">VIEW</option>
                        <option value="DOWNLOAD">DOWNLOAD</option>
                      </select>
                      <button
                        type="button"
                        className="btn btn-danger btn-sm"
                        onClick={() => handleRevoke(share)}
                        disabled={isBusy}
                      >
                        {isBusy ? "Updating..." : "Revoke"}
                      </button>
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
}
