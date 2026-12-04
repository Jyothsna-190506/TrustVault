import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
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
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const infoMessage = location.state?.message || "";
  const redirectTo = location.state?.from?.pathname || "/vault";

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
    <section className="auth-container">
      <div className="status-card">
        <h1>Sign in to TrustVault</h1>
        <p className="muted-text">
          Access your private documents and encrypted audit trails using server-verified sessions.
        </p>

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
            <input
              id="login-password"
              type="password"
              name="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter your password"
              required
            />
          </div>

          <button type="submit" className="btn btn-primary btn-full" disabled={submitting}>
            {submitting ? "Signing in..." : "Sign in"}
          </button>
        </form>

        <p className="form-footer">
          Don&apos;t have an account? <Link to="/register">Create one</Link>
        </p>
      </div>
    </section>
  );
}
