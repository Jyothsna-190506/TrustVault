import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { listDocuments } from "../api/documents";
import { listSharedWithMe } from "../api/sharing";
import ScrollReveal from "../components/ScrollReveal";
import UploadDocumentModal from "../components/UploadDocumentModal";
import { FileTypeIcon } from "../components/VaultIllustrations";
import { useAuth } from "../context/AuthContext";
import { extractApiError, formatBytes, formatDate, formatMimeLabel } from "../utils/formatters";

export default function DashboardPage() {
  const { user } = useAuth();
  const [ownedData, setOwnedData] = useState({ count: 0, results: [] });
  const [sharedData, setSharedData] = useState({ count: 0, results: [] });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [uploadOpen, setUploadOpen] = useState(false);

  const loadWorkspace = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [owned, shared] = await Promise.all([
        listDocuments({ page: 1, pageSize: 50 }),
        listSharedWithMe({ page: 1, pageSize: 50 }),
      ]);
      setOwnedData(owned);
      setSharedData(shared);
    } catch (err) {
      setError(extractApiError(err, "Unable to load workspace statistics."));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadWorkspace();
  }, [loadWorkspace]);

  const stats = useMemo(() => {
    const ownedDocs = ownedData.results || [];
    const totalBytes = ownedDocs.reduce((sum, doc) => sum + (doc.file_size || 0), 0);
    const activeShares = ownedDocs.reduce((sum, doc) => sum + (doc.active_share_count || 0), 0);
    return {
      ownedCount: ownedData.count || 0,
      sharedWithMeCount: sharedData.count || 0,
      activeShares,
      totalBytes,
    };
  }, [ownedData, sharedData]);

  const recentDocuments = useMemo(() => {
    return (ownedData.results || []).slice(0, 5);
  }, [ownedData]);

  const recentActivity = useMemo(() => {
    const ownedEvents = (ownedData.results || []).map((doc) => ({
      id: `upload-${doc.id}`,
      label: `Uploaded "${doc.title}"`,
      detail: `${formatMimeLabel(doc.mime_type)} • ${formatBytes(doc.file_size)}`,
      timestamp: doc.created_at,
      badge: doc.active_share_count ? `Shared (${doc.active_share_count})` : "Private",
    }));
    const sharedEvents = (sharedData.results || []).map((item) => ({
      id: `share-${item.share_id}`,
      label: `Received "${item.title}"`,
      detail: `Shared by ${item.shared_by_email}`,
      timestamp: item.shared_at,
      badge: item.permission,
    }));

    return [...ownedEvents, ...sharedEvents]
      .sort((a, b) => new Date(b.timestamp) - new Date(a.timestamp))
      .slice(0, 6);
  }, [ownedData, sharedData]);

  return (
    <div className="page-shell">
      <div className="dashboard-stack">
        {/* Welcome Hero Banner */}
        <section className="dashboard-hero sunset-gradient-canvas">
          <div>
            <span className="pill-badge badge-plum">Vaultora Workspace</span>
            <h1 style={{ marginTop: "0.75rem" }}>
              Welcome back, <em className="accent-italic" style={{ color: "var(--caramel)" }}>{user.full_name}</em>
            </h1>
            <p className="plum-muted">
              Secure Document Access &amp; Governance — manage your private files, oversee active recipient permissions, and upload documents safely.
            </p>
          </div>
          <div className="hero-actions">
            <button type="button" className="btn btn-caramel" onClick={() => setUploadOpen(true)}>
              + Upload Document
            </button>
            <Link to="/vault" className="btn btn-ghost-light">
              Open My Documents
            </Link>
          </div>
        </section>

        {error && (
          <div className="alert alert-error" role="alert">
            {error}
          </div>
        )}

        {/* Real-Data Statistic Cards */}
        <section className="stats-grid" aria-label="Workspace statistics">
          <ScrollReveal delay={40}>
            <div className="stat-card">
              <div className="stat-label">Owned Documents</div>
              <div className="stat-value">{loading ? "—" : stats.ownedCount}</div>
              <p className="muted-text small-text">Stored in your private vault</p>
            </div>
          </ScrollReveal>

          <ScrollReveal delay={100}>
            <div className="stat-card">
              <div className="stat-label">Active Shares Granted</div>
              <div className="stat-value">{loading ? "—" : stats.activeShares}</div>
              <p className="muted-text small-text">Live recipient grants</p>
            </div>
          </ScrollReveal>

          <ScrollReveal delay={160}>
            <div className="stat-card">
              <div className="stat-label">Shared With Me</div>
              <div className="stat-value">{loading ? "—" : stats.sharedWithMeCount}</div>
              <p className="muted-text small-text">Accessible from other owners</p>
            </div>
          </ScrollReveal>

          <ScrollReveal delay={220}>
            <div className="stat-card">
              <div className="stat-label">Vault Storage</div>
              <div className="stat-value">{loading ? "—" : formatBytes(stats.totalBytes)}</div>
              <p className="muted-text small-text">Across your uploaded files</p>
            </div>
          </ScrollReveal>
        </section>

        {/* Recent Documents + Plum Activity Panel */}
        <section className="dashboard-columns">
          <ScrollReveal delay={100}>
            <div className="cream-panel">
              <div className="section-header" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "1rem" }}>
                <div>
                  <h2 style={{ margin: 0 }}>Recent Documents</h2>
                  <p className="muted-text small-text">Latest private files you own</p>
                </div>
                <Link to="/vault" className="btn btn-secondary btn-sm">
                  View all
                </Link>
              </div>

              {loading ? (
                <p className="muted-text" style={{ marginTop: "1rem" }}>Loading documents...</p>
              ) : recentDocuments.length === 0 ? (
                <div className="empty-vault">
                  <h3>No documents uploaded yet</h3>
                  <p className="muted-text small-text">
                    Use the Upload Document shortcut above to add your first private file.
                  </p>
                </div>
              ) : (
                <ul className="activity-list">
                  {recentDocuments.map((doc) => (
                    <li key={doc.id} className="activity-item">
                      <div className="doc-name-cell">
                        <FileTypeIcon mimeType={doc.mime_type} />
                        <div>
                          <strong style={{ display: "block" }}>{doc.title}</strong>
                          <span className="muted-text small-text">
                            {formatMimeLabel(doc.mime_type)} • {formatBytes(doc.file_size)}
                          </span>
                        </div>
                      </div>
                      <span className="pill-badge badge-cream">
                        {doc.active_share_count ? `Shared (${doc.active_share_count})` : "Private"}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </ScrollReveal>

          <ScrollReveal delay={180}>
            <div className="plum-panel">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "1rem" }}>
                <div>
                  <h2 style={{ margin: 0, color: "var(--text-ivory)" }}>Recent Activity</h2>
                  <p className="plum-muted small-text">Derived from your live uploads and active shares</p>
                </div>
                <Link to="/shared-with-me" className="btn btn-ghost-light btn-sm">
                  Shared
                </Link>
              </div>

              {loading ? (
                <p className="plum-muted" style={{ marginTop: "1rem" }}>Loading activity...</p>
              ) : recentActivity.length === 0 ? (
                <p className="plum-muted" style={{ marginTop: "1.25rem" }}>
                  No recent vault activity yet.
                </p>
              ) : (
                <ul className="activity-list">
                  {recentActivity.map((event) => (
                    <li key={event.id} className="activity-item activity-item-plum">
                      <div>
                        <strong style={{ display: "block", color: "var(--text-ivory)" }}>{event.label}</strong>
                        <span className="plum-muted small-text">
                          {event.detail} • {formatDate(event.timestamp)}
                        </span>
                      </div>
                      <span className="pill-badge badge-plum">{event.badge}</span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </ScrollReveal>
        </section>
      </div>

      <UploadDocumentModal
        open={uploadOpen}
        onClose={() => setUploadOpen(false)}
        onUploaded={() => loadWorkspace()}
      />
    </div>
  );
}
