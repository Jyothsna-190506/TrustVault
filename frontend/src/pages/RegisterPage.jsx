import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { AnimatedVaultIllustration } from "../components/VaultIllustrations";
import { useAuth } from "../context/AuthContext";

function parseFieldErrors(data) {
  if (!data || typeof data !== "object") {
    return { general: "Registration failed. Please review your details and try again.", fields: {} };
  }

  const fields = {};
  const generalMessages = [];

  for (const [key, value] of Object.entries(data)) {
    const messages = Array.isArray(value) ? value : [String(value)];
    if (key === "detail" || key === "non_field_errors") {
      generalMessages.push(...messages);
    } else {
      fields[key] = messages.join(" ");
    }
  }

  return {
    general: generalMessages.join(" "),
    fields,
  };
}

export default function RegisterPage() {
  const { register } = useAuth();
  const navigate = useNavigate();

  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [passwordConfirm, setPasswordConfirm] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const [fieldErrors, setFieldErrors] = useState({});
  const [generalError, setGeneralError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(event) {
    event.preventDefault();
    setFieldErrors({});
    setGeneralError("");
    setSubmitting(true);

    try {
      const data = await register({
        full_name: fullName,
        email,
        password,
        password_confirm: passwordConfirm,
      });
      navigate("/login", {
        replace: true,
        state: {
          message: data?.detail || "Registration successful. Please sign in.",
        },
      });
    } catch (err) {
      const parsed = parseFieldErrors(err?.response?.data);
      setFieldErrors(parsed.fields);
      if (parsed.general) {
        setGeneralError(parsed.general);
      } else if (Object.keys(parsed.fields).length === 0) {
        setGeneralError("Registration failed. Please try again.");
      }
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
              Own every document you <em className="accent-italic" style={{ color: "var(--caramel)" }}>share</em>.
            </h2>
            <p className="plum-muted">
              Create your Vaultora account to upload private documents, enforce VIEW or DOWNLOAD permissions, and revoke access instantly.
            </p>
            <ul className="auth-highlights">
              <li>PBKDF2 password hashing &amp; validator enforcement</li>
              <li>Private Supabase storage with zero public links</li>
              <li>Append-only SHA-256 hash-chained audit logs</li>
            </ul>
          </div>
          <div style={{ display: "flex", justifyContent: "center" }}>
            <AnimatedVaultIllustration compact />
          </div>
        </div>

        <div className="auth-form-side">
          <h1>Create Vaultora account</h1>
          <p className="muted-text">Use a strong password of at least 10 characters.</p>

          {generalError && (
            <div className="alert alert-error" role="alert">
              {generalError}
            </div>
          )}

          <form onSubmit={handleSubmit} className="form-stack" noValidate>
            <div className="form-field">
              <label htmlFor="register-name">Full name</label>
              <input
                id="register-name"
                type="text"
                name="full_name"
                autoComplete="name"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="Jane Doe"
                required
              />
              {fieldErrors.full_name && <span className="field-error">{fieldErrors.full_name}</span>}
            </div>

            <div className="form-field">
              <label htmlFor="register-email">Email address</label>
              <input
                id="register-email"
                type="email"
                name="email"
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="jane@company.com"
                required
              />
              {fieldErrors.email && <span className="field-error">{fieldErrors.email}</span>}
            </div>

            <div className="form-field">
              <label htmlFor="register-password">Password</label>
              <div className="input-wrapper">
                <input
                  id="register-password"
                  type={showPassword ? "text" : "password"}
                  name="password"
                  autoComplete="new-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Minimum 10 characters"
                  required
                />
                <button
                  type="button"
                  className="pw-toggle-btn"
                  onClick={() => setShowPassword((prev) => !prev)}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                >
                  {showPassword ? "Hide" : "Show"}
                </button>
              </div>
              {fieldErrors.password && <span className="field-error">{fieldErrors.password}</span>}
            </div>

            <div className="form-field">
              <label htmlFor="register-password-confirm">Confirm password</label>
              <div className="input-wrapper">
                <input
                  id="register-password-confirm"
                  type={showConfirm ? "text" : "password"}
                  name="password_confirm"
                  autoComplete="new-password"
                  value={passwordConfirm}
                  onChange={(e) => setPasswordConfirm(e.target.value)}
                  placeholder="Re-enter your password"
                  required
                />
                <button
                  type="button"
                  className="pw-toggle-btn"
                  onClick={() => setShowConfirm((prev) => !prev)}
                  aria-label={showConfirm ? "Hide confirmation password" : "Show confirmation password"}
                >
                  {showConfirm ? "Hide" : "Show"}
                </button>
              </div>
              {fieldErrors.password_confirm && (
                <span className="field-error">{fieldErrors.password_confirm}</span>
              )}
            </div>

            <button type="submit" className="btn btn-primary btn-full" disabled={submitting}>
              {submitting ? "Creating account..." : "Create Vaultora Account"}
            </button>
          </form>

          <p className="form-footer">
            Already registered? <Link to="/login">Sign in</Link>
          </p>
        </div>
      </div>
    </section>
  );
}
