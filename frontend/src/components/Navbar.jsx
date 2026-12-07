import { useState } from "react";
import { Link, NavLink, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

export default function Navbar() {
  const { user, isAuthenticated, logout } = useAuth();
  const navigate = useNavigate();
  const [loggingOut, setLoggingOut] = useState(false);

  async function handleLogout() {
    setLoggingOut(true);
    try {
      await logout();
      navigate("/login", {
        replace: true,
        state: { message: "You have been signed out." },
      });
    } finally {
      setLoggingOut(false);
    }
  }

  return (
    <header className="topbar">
      <div className="topbar-left">
        <Link to={isAuthenticated ? "/vault" : "/login"} className="brand">
          TrustVault
        </Link>
        {isAuthenticated && (
          <nav className="nav-links" aria-label="Main navigation">
            <NavLink to="/vault" className="nav-link">
              My Documents
            </NavLink>
            <NavLink to="/shared-with-me" className="nav-link">
              Shared With Me
            </NavLink>
            <NavLink to="/profile" className="nav-link">
              Profile
            </NavLink>
          </nav>
        )}
      </div>

      <div className="topbar-right">
        {isAuthenticated ? (
          <>
            <span className="user-pill" title={user.email}>
              {user.full_name}
            </span>
            <button
              type="button"
              className="btn btn-secondary"
              onClick={handleLogout}
              disabled={loggingOut}
            >
              {loggingOut ? "Signing out..." : "Sign out"}
            </button>
          </>
        ) : (
          <nav className="nav-links" aria-label="Authentication navigation">
            <NavLink to="/login" className="nav-link">
              Sign in
            </NavLink>
            <NavLink to="/register" className="btn btn-primary btn-sm">
              Create account
            </NavLink>
          </nav>
        )}
      </div>
    </header>
  );
}
