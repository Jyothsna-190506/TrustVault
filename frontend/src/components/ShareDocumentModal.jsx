import { useCallback, useEffect, useState } from "react";
import {
  createDocumentShare,
  listDocumentShares,
  revokeShare,
  updateSharePermission,
} from "../api/sharing";
import { extractApiError, formatDate } from "../utils/formatters";
import { SecurityLockBanner } from "./VaultIllustrations";

export default function ShareDocumentModal({ doc, onClose, onSharesChanged }) {
  const [shares, setShares] = useState([]);
  const [loading, setLoading] = useState(true);
  const [recipientEmail, setRecipientEmail] = useState("");
  const [permission, setPermission] = useState("VIEW");
  const [submitting, setSubmitting] = useState(false);
  const [busyShareId, setBusyShareId] = useState(null);
  const [error, setError] = useState("");
  const [lockMessage, setLockMessage] = useState("");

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
    setLockMessage("");
    setError("");
    loadShares();
  }, [loadShares]);

  if (!doc) {
    return null;
  }

  async function handleShareSubmit(event) {
    event.preventDefault();
    setError("");
    setLockMessage("");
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
      setLockMessage(`Access granted to ${created.recipient_email} (${created.permission}).`);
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
    setLockMessage("");
    setBusyShareId(shareId);
    try {
      const updated = await updateSharePermission(shareId, nextPermission);
      setShares((prev) => prev.map((item) => (item.id === shareId ? updated : item)));
      setLockMessage(`Permission updated for ${updated.recipient_email} → ${updated.permission}.`);
    } catch (err) {
      setError(extractApiError(err, "Unable to update permission."));
    } finally {
      setBusyShareId(null);
    }
  }

  async function handleRevoke(share) {
    setError("");
    setLockMessage("");
    setBusyShareId(share.id);
    try {
      await revokeShare(share.id);
      setShares((prev) => prev.filter((item) => item.id !== share.id));
      setLockMessage(`Access immediately revoked for ${share.recipient_email}.`);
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

        <SecurityLockBanner message={lockMessage} />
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

          <button type="submit" className="btn btn-primary btn-sm" style={{ height: 42 }} disabled={submitting}>
            {submitting ? "Sharing..." : "Grant Access"}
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
                      <span
                        className={`perm-badge ${
                          share.permission === "DOWNLOAD" ? "perm-download" : "perm-view"
                        }`}
                      >
                        {share.permission}
                      </span>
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
