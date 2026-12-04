import { Link } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

export default function VaultHomePage() {
  const { user } = useAuth();

  return (
    <section className="status-card">
      <h1>Welcome, {user.full_name}</h1>
      <p className="muted-text">
        Your session is verified server-side for <strong>{user.email}</strong>.
      </p>

      <div className="vault-grid">
        <div className="vault-tile">
          <h2>My Documents</h2>
          <p className="muted-text">
            Private encrypted-at-rest document uploads and owner management will arrive in Phase 3.
          </p>
        </div>
        <div className="vault-tile">
          <h2>Shared With Me</h2>
          <p className="muted-text">
            Role-enforced VIEW and DOWNLOAD access for shared files will arrive in Phase 4.
          </p>
        </div>
        <div className="vault-tile">
          <h2>Profile &amp; Session</h2>
          <p className="muted-text">
            Update your display name or review account details.
          </p>
          <Link to="/profile" className="btn btn-secondary btn-sm">
            Manage profile
          </Link>
        </div>
      </div>
    </section>
  );
}
