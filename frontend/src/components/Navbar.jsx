import { useEffect, useState } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { TrustVaultLogoMark } from "./VaultIllustrations";

export default function Navbar() {
  const { user, isAuthenticated, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [loggingOut, setLoggingOut] = useState(false);
  const [scrolled, setScrolled] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    function onScroll() {
      setScrolled(window.scrollY > 12);
    }
    window.addEventListener("scroll", onScroll, { passive: true });
    onScroll();
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  useEffect(() => {
    setMobileOpen(false);
  }, [location.pathname]);

  async function handleLogout() {
    setLoggingOut(true);
    try {
      await logout();
      navigate("/login", {
        replace: true,
        state: { message: "You have been signed out securely." },
      });
    } finally {
      setLoggingOut(false);
    }
  }

  return (
    <header className={`topbar ${scrolled ? "topbar-scrolled" : ""}`}>
      <div className="topbar-inner">
        <div className="topbar-left">
          <Link to="/" className="brand">
            <TrustVaultLogoMark size={34} />
            <span>TrustVault</span>
          </Link>

          <nav className="nav-links desktop-nav" aria-label="Primary navigation">
            <NavLink to="/" end className="nav-link">
              Home
            </NavLink>
            {isAuthenticated && (
              <>
                <NavLink to="/dashboard" className="nav-link">
                  Dashboard
                </NavLink>
                <NavLink to="/vault" className="nav-link">
                  My Documents
                </NavLink>
                <NavLink to="/shared-with-me" className="nav-link">
                  Shared With Me
                </NavLink>
                <NavLink to="/profile" className="nav-link">
                  Profile
                </NavLink>
              </>
            )}
          </nav>
        </div>

        <div className="topbar-right desktop-auth-actions">
          {isAuthenticated ? (
            <>
              <span className="user-pill" title={user.email}>
                <span className="user-dot" aria-hidden="true" />
                {user.full_name}
              </span>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={handleLogout}
                disabled={loggingOut}
              >
                {loggingOut ? "Signing out..." : "Sign out"}
              </button>
            </>
          ) : (
            <>
              <NavLink to="/login" className="nav-link">
                Sign in
              </NavLink>
              <NavLink to="/register" className="btn btn-primary btn-sm">
                Get Started
              </NavLink>
            </>
          )}
        </div>

        <button
          type="button"
          className="mobile-menu-btn"
          aria-expanded={mobileOpen}
          aria-label={mobileOpen ? "Close navigation menu" : "Open navigation menu"}
          onClick={() => setMobileOpen((prev) => !prev)}
        >
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            {mobileOpen ? (
              <path d="M18 6L6 18M6 6l12 12" strokeLinecap="round" />
            ) : (
              <path d="M3 7h18M3 12h18M3 17h18" strokeLinecap="round" />
            )}
          </svg>
        </button>
      </div>

      <div className={`mobile-drawer ${mobileOpen ? "open" : ""}`}>
        <NavLink to="/" end className="nav-link">
          Home
        </NavLink>
        {isAuthenticated ? (
          <>
            <NavLink to="/dashboard" className="nav-link">
              Dashboard
            </NavLink>
            <NavLink to="/vault" className="nav-link">
              My Documents
            </NavLink>
            <NavLink to="/shared-with-me" className="nav-link">
              Shared With Me
            </NavLink>
            <NavLink to="/profile" className="nav-link">
              Profile
            </NavLink>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", paddingTop: "0.5rem" }}>
              <span className="user-pill">
                <span className="user-dot" aria-hidden="true" />
                {user.full_name}
              </span>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={handleLogout}
                disabled={loggingOut}
              >
                {loggingOut ? "Signing out..." : "Sign out"}
              </button>
            </div>
          </>
        ) : (
          <div style={{ display: "flex", gap: "0.65rem", paddingTop: "0.4rem" }}>
            <NavLink to="/login" className="btn btn-secondary btn-sm">
              Sign in
            </NavLink>
            <NavLink to="/register" className="btn btn-primary btn-sm">
              Get Started
            </NavLink>
          </div>
        )}
      </div>
    </header>
  );
}
