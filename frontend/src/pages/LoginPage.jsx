import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { AnimatedVaultIllustration } from "../components/VaultIllustrations";
import { useAuth } from "../context/AuthContext";

function extractLoginError(err) {
  if (err?.response?.status === 429) {
    return "Too many login attempts. Please wait a minute and try again.";
  }
  const detail = err?.response?.data?.detail;
  if (typeof detail === "string" && detail) {
    return detail;
  }
  return "Unable to sign in. Please check your credentials and try again.";
}

export default function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const infoMessage = location.state?.message || "";
  const redirectTo = location.state?.from?.pathname || "/dashboard";

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");
    setSubmitting(true);

    try {
      await login({ email, password });
      navigate(redirectTo, { replace: true });
    } catch (err) {
      setError(extractLoginError(err));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <section className="auth-split-shell">
      <div className="auth-split-card">
        <div className="auth-plum-side sunset-gradient-canvas">
          <div>
            <span className="pill-badge badge-plum">Vaultora • Secure Document Access &amp; Governance</span>
            <h2 style={{ marginTop: "1rem" }}>
              Welcome back to your <em className="accent-italic" style={{ color: "var(--caramel)" }}>private</em> vault.
            </h2>
            <p className="plum-muted">
              Every login rotates your server-side session key and records a tamper-evident audit entry.
            </p>
            <ul className="auth-highlights">
              <li>HttpOnly, CSRF-protected server sessions</li>
              <li>Zero tokens stored in browser localStorage</li>
              <li>Live permission enforcement on every document request</li>
            </ul>
          </div>
          <div style={{ display: "flex", justifyContent: "center" }}>
            <AnimatedVaultIllustration compact />
          </div>
        </div>

        <div className="auth-form-side">
          <h1>Sign in to Vaultora</h1>
          <p className="muted-text">Enter your registered email and password to continue.</p>

          {infoMessage && <div className="alert alert-success">{infoMessage}</div>}
          {error && (
            <div className="alert alert-error" role="alert">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="form-stack" noValidate>
            <div className="form-field">
              <label htmlFor="login-email">Email address</label>
              <input
                id="login-email"
                type="email"
                name="email"
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@company.com"
                required
              />
            </div>

            <div className="form-field">
              <label htmlFor="login-password">Password</label>
              <div className="input-wrapper">
                <input
                  id="login-password"
                  type={showPassword ? "text" : "password"}
                  name="password"
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Enter your password"
                  required
                />
                <button
                  type="button"
                  className="pw-toggle-btn"
                  onClick={() => setShowPassword((prev) => !prev)}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                >
                  {showPassword ? (
                    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                      <path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94" />
                      <path d="M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19" />
                      <line x1="1" y1="1" x2="23" y2="23" />
                    </svg>
                  ) : (
                    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                      <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z" />
                      <circle cx="12" cy="12" r="3" />
                    </svg>
                  )}
                </button>
              </div>
            </div>

            <button type="submit" className="btn btn-primary btn-full" disabled={submitting}>
              {submitting ? "Signing in..." : "Sign in to Vaultora"}
            </button>
          </form>

          <p className="form-footer">
            Don&apos;t have an account? <Link to="/register">Create one</Link>
          </p>
        </div>
      </div>
    </section>
  );
}
