import { useEffect, useState } from "react";
import { SecurityLockBanner } from "../components/VaultIllustrations";
import { useAuth } from "../context/AuthContext";
import { formatDate } from "../utils/formatters";

export default function ProfilePage() {
  const { user, updateProfile } = useAuth();
  const [fullName, setFullName] = useState(user?.full_name || "");
  const [lockMessage, setLockMessage] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    setFullName(user?.full_name || "");
  }, [user]);

  async function handleSubmit(event) {
    event.preventDefault();
    setLockMessage("");
    setError("");
    setSaving(true);

    try {
      await updateProfile({ full_name: fullName });
      setLockMessage("Profile updated securely. Account identity and privilege boundaries remain intact.");
    } catch (err) {
      const msg =
        err?.response?.data?.full_name?.[0] ||
        err?.response?.data?.detail ||
        "Unable to update profile.";
      setError(msg);
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="page-shell">
      <div className="auth-split-card" style={{ maxWidth: 940, margin: "0 auto" }}>
        <div className="auth-plum-side sunset-gradient-canvas">
          <div>
            <span className="pill-badge badge-plum">Vaultora • Verified Account</span>
            <h2 style={{ marginTop: "1rem" }}>{user.full_name}</h2>
            <p className="plum-muted">{user.email}</p>
          </div>
          <div className="activity-item activity-item-plum" style={{ flexDirection: "column" }}>
            <span className="small-text plum-muted">Member since</span>
            <strong>{user.created_at ? formatDate(user.created_at) : "Active session"}</strong>
          </div>
        </div>

        <div className="auth-form-side">
          <h1>Account Profile</h1>
          <p className="muted-text">
            Vaultora Secure Document Access &amp; Governance — only permitted profile fields can be modified. Email and role privileges are immutable here.
          </p>

          <SecurityLockBanner message={lockMessage} />
          {error && (
            <div className="alert alert-error" role="alert">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="form-stack">
            <div className="form-field">
              <label htmlFor="profile-email">Email address</label>
              <input id="profile-email" type="email" value={user.email} disabled />
            </div>

            <div className="form-field">
              <label htmlFor="profile-name">Full name</label>
              <input
                id="profile-name"
                type="text"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                required
              />
            </div>

            <button type="submit" className="btn btn-primary" disabled={saving}>
              {saving ? "Saving..." : "Save changes"}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
