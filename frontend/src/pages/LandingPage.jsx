import { Link } from "react-router-dom";
import ScrollReveal from "../components/ScrollReveal";
import {
  AnimatedVaultIllustration,
  SecureTransferDiagram,
} from "../components/VaultIllustrations";
import { useAuth } from "../context/AuthContext";

const FLOATING_CARDS = [
  {
    cls: "float-card-1",
    title: "Confidential_Brief.pdf",
    meta: "VIEW ONLY",
  },
  {
    cls: "float-card-2",
    title: "NDA_Agreement.docx",
    meta: "DOWNLOAD",
  },
  {
    cls: "float-card-3",
    title: "Audit_Ledger.txt",
    meta: "SHA-256 VERIFIED",
  },
  {
    cls: "float-card-4",
    title: "Board_Deck.png",
    meta: "PRIVATE VAULT",
  },
];

export default function LandingPage() {
  const { isAuthenticated } = useAuth();

  return (
    <div className="landing-wrapper">
      {/* Hero Section: Animated Sunset Plum Gradient */}
      <section className="hero-section sunset-gradient-canvas">
        <div className="hero-glow-orb" aria-hidden="true" />
        <div className="hero-grid">
          <div>
            <span className="hero-eyebrow">
              Vaultora — Secure Document Access &amp; Governance
            </span>
            <h1 className="hero-title">
              Your Documents.
              <br />
              Your <span className="hero-italic">Trust</span>.
              <br />
              Your Control.
            </h1>
            <p className="hero-subtitle">
              Share documents securely, control who can access them, and stay in
              control of every interaction.
            </p>
            <div className="hero-actions">
              <Link
                to={isAuthenticated ? "/dashboard" : "/register"}
                className="btn btn-caramel"
              >
                {isAuthenticated ? "Open Workspace" : "Get Started"}
              </Link>
              <a href="#features" className="btn btn-ghost-light">
                Explore Features
              </a>
            </div>
          </div>

          <div className="hero-visual-stage">
            <AnimatedVaultIllustration />
            {FLOATING_CARDS.map((card) => (
              <div key={card.title} className={`floating-doc-card ${card.cls}`} aria-hidden="true">
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#B37049" strokeWidth="2">
                  <path d="M14 2H7a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V7z" />
                  <path d="M14 2v5h5" />
                </svg>
                <div>
                  <strong>{card.title}</strong>
                  <span>{card.meta}</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Editorial Warm Cream Features Section */}
      <ScrollReveal>
        <section id="features" className="features-cream-block">
          <div className="editorial-section-head">
            <div>
              <span className="pill-badge badge-cream">Security by Design</span>
              <h2 style={{ marginTop: "0.75rem" }}>
                Built for <em className="accent-italic">uncompromising</em> document governance
              </h2>
            </div>
            <p className="muted-text" style={{ maxWidth: 420 }}>
              Every permission check runs on the server against PostgreSQL before a single byte leaves private storage.
            </p>
          </div>

          <div className="features-grid">
            <ScrollReveal delay={50}>
              <article className="feature-card">
                <span className="feature-icon-circle" aria-hidden="true">
                  <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                    <rect x="3" y="11" width="18" height="10" rx="3" />
                    <path d="M7 11V7a5 5 0 0 1 10 0v4" />
                  </svg>
                </span>
                <h3>1. Secure Document Storage</h3>
                <p className="muted-text small-text">
                  Files live in a private Supabase Storage bucket with unpredictable UUID keys, SHA-256 verification, and zero public URLs.
                </p>
              </article>
            </ScrollReveal>

            <ScrollReveal delay={120}>
              <article className="feature-card">
                <span className="feature-icon-circle" aria-hidden="true">
                  <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                    <path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2" />
                    <circle cx="9" cy="7" r="4" />
                    <path d="M23 21v-2a4 4 0 0 0-3-3.87" />
                    <path d="M16 3.13a4 4 0 0 1 0 7.75" />
                  </svg>
                </span>
                <h3>2. Controlled Sharing</h3>
                <p className="muted-text small-text">
                  Share strictly with registered Vaultora users by email. Only document owners can create, edit, or revoke shares.
                </p>
              </article>
            </ScrollReveal>

            <ScrollReveal delay={190}>
              <article className="feature-card">
                <span className="feature-icon-circle" aria-hidden="true">
                  <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                    <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z" />
                    <circle cx="12" cy="12" r="3" />
                  </svg>
                </span>
                <h3>3. VIEW &amp; DOWNLOAD Roles</h3>
                <p className="muted-text small-text">
                  Grant inline preview-only VIEW access or full DOWNLOAD privileges—independently enforced at content and download endpoints.
                </p>
              </article>
            </ScrollReveal>

            <ScrollReveal delay={250} className="feature-card feature-card-wide">
              <article>
                <span className="pill-badge badge-plum" style={{ marginBottom: "0.9rem" }}>
                  Zero Stale Permissions
                </span>
                <h3>4. Immediate Access Revocation</h3>
                <p className="small-text" style={{ marginBottom: 0 }}>
                  Revoking a recipient takes effect on the very next request. Because documents are proxied through Django and checked live against PostgreSQL, old URLs, cached tabs, and re-login attempts are immediately denied.
                </p>
              </article>
            </ScrollReveal>

            <ScrollReveal delay={310}>
              <article className="feature-card">
                <span className="feature-icon-circle" aria-hidden="true">
                  <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                    <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
                  </svg>
                </span>
                <h3>5. Tamper-Evident Audit Trails</h3>
                <p className="muted-text small-text">
                  Every login, upload, view, download, share, revocation, and denied access attempt is recorded in an append-only SHA-256 hash chain.
                </p>
              </article>
            </ScrollReveal>
          </div>
        </section>
      </ScrollReveal>

      {/* Deep Plum Secure Document Transfer Section */}
      <ScrollReveal>
        <section className="transfer-plum-block">
          <div className="editorial-section-head">
            <div>
              <span className="pill-badge badge-plum">How Vaultora Protects Every Byte</span>
              <h2 style={{ marginTop: "0.75rem", color: "var(--text-ivory)" }}>
                Backend-mediated delivery from <em className="accent-italic" style={{ color: "var(--caramel)" }}>owner to recipient</em>
              </h2>
            </div>
            <p className="plum-muted" style={{ maxWidth: 420 }}>
              No permanent public storage links are ever minted. Authorization happens inside Django before retrieving private bytes.
            </p>
          </div>
          <SecureTransferDiagram />
        </section>
      </ScrollReveal>

      {/* Warm Beige CTA Band */}
      <ScrollReveal>
        <section className="landing-cta-banner">
          <div>
            <h2>Ready to lock down your sensitive files?</h2>
            <p className="muted-text">
              Create your Vaultora account in seconds with server-side session security.
            </p>
          </div>
          <div className="hero-actions">
            {isAuthenticated ? (
              <Link to="/vault" className="btn btn-plum">
                Go to My Documents
              </Link>
            ) : (
              <>
                <Link to="/register" className="btn btn-primary">
                  Create Free Account
                </Link>
                <Link to="/login" className="btn btn-secondary">
                  Sign in
                </Link>
              </>
            )}
          </div>
        </section>
      </ScrollReveal>
    </div>
  );
}
