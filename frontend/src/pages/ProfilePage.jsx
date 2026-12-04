import { useEffect, useState } from "react";
import { useAuth } from "../context/AuthContext";

export default function ProfilePage() {
  const { user, updateProfile } = useAuth();
  const [fullName, setFullName] = useState(user?.full_name || "");
  const [success, setSuccess] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    setFullName(user?.full_name || "");
  }, [user]);

  async function handleSubmit(event) {
    event.preventDefault();
    setSuccess("");
    setError("");
    setSaving(true);

    try {
      await updateProfile({ full_name: fullName });
      setSuccess("Profile updated successfully.");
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
    <section className="auth-container">
      <div className="status-card">
        <h1>Account Profile</h1>
        <p className="muted-text">
          Only permitted profile fields can be modified. Account privileges and email cannot be altered here.
        </p>

        {success && <div className="alert alert-success">{success}</div>}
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
    </section>
  );
}
