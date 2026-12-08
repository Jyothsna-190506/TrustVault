export function TrustVaultLogoMark({ size = 32 }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 36 36"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
    >
      <rect width="36" height="36" rx="10" fill="#1A1124" />
      <rect x="3.5" y="3.5" width="29" height="29" rx="7.5" stroke="#EFC99C" strokeOpacity="0.4" />
      <circle cx="18" cy="18" r="8.5" stroke="#B37049" strokeWidth="2.2" />
      <circle cx="18" cy="18" r="3" fill="#EFC99C" />
      <path d="M18 9.5V13M18 23V26.5M9.5 18H13M23 18H26.5" stroke="#EFC99C" strokeWidth="1.8" strokeLinecap="round" />
    </svg>
  );
}

export function AnimatedVaultIllustration({ compact = false }) {
  return (
    <svg
      viewBox="0 0 320 320"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className="vault-illustration"
      style={compact ? { maxWidth: 240 } : undefined}
      aria-label="Animated TrustVault security vault"
    >
      <defs>
        <radialGradient id="vaultWarmGlow" cx="50%" cy="50%" r="55%">
          <stop offset="0%" stopColor="#EFC99C" stopOpacity="0.95" />
          <stop offset="55%" stopColor="#B37049" stopOpacity="0.55" />
          <stop offset="100%" stopColor="#1A1124" stopOpacity="0" />
        </radialGradient>
        <linearGradient id="vaultBodyGrad" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#2D1E3A" />
          <stop offset="100%" stopColor="#1A1124" />
        </linearGradient>
        <linearGradient id="vaultDoorGrad" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#3B2948" />
          <stop offset="100%" stopColor="#211716" />
        </linearGradient>
      </defs>

      {/* Outer Vault Frame */}
      <rect x="44" y="42" width="232" height="236" rx="30" fill="url(#vaultBodyGrad)" stroke="#EFC99C" strokeOpacity="0.35" strokeWidth="2" />
      <rect x="64" y="62" width="192" height="196" rx="22" fill="#140C1C" stroke="#B37049" strokeOpacity="0.45" strokeWidth="1.5" />

      {/* Warm Interior Light */}
      <circle cx="160" cy="160" r="88" fill="url(#vaultWarmGlow)" className="vault-inner-glow" />

      {/* Emerging Document Card inside Vault */}
      <g className="vault-emerging-doc">
        <rect x="114" y="102" width="92" height="114" rx="12" fill="#FAF5EE" stroke="#EFC99C" strokeWidth="1.5" />
        <rect x="128" y="120" width="42" height="7" rx="3.5" fill="#B37049" />
        <rect x="128" y="136" width="64" height="5" rx="2.5" fill="#35251F" fillOpacity="0.22" />
        <rect x="128" y="148" width="56" height="5" rx="2.5" fill="#35251F" fillOpacity="0.22" />
        <rect x="128" y="160" width="48" height="5" rx="2.5" fill="#35251F" fillOpacity="0.18" />
        <rect x="128" y="182" width="54" height="18" rx="9" fill="#1A1124" />
        <text x="155" y="194" textAnchor="middle" fill="#EFC99C" fontSize="8" fontWeight="700" fontFamily="DM Sans, sans-serif">
          ENCRYPTED
        </text>
      </g>

      {/* Swinging Vault Door + Rotating Lock Wheel */}
      <g className="vault-door-group">
        <rect x="76" y="74" width="168" height="172" rx="18" fill="url(#vaultDoorGrad)" fillOpacity="0.92" stroke="#EFC99C" strokeOpacity="0.42" strokeWidth="1.5" />
        {/* Hinges */}
        <rect x="70" y="96" width="12" height="28" rx="4" fill="#B37049" />
        <rect x="70" y="196" width="12" height="28" rx="4" fill="#B37049" />

        {/* Lock Wheel */}
        <g className="vault-wheel">
          <circle cx="160" cy="165" r="36" fill="#211716" stroke="#EFC99C" strokeWidth="2.5" />
          <circle cx="160" cy="165" r="24" stroke="#B37049" strokeWidth="2" strokeDasharray="6 4" />
          <line x1="160" y1="129" x2="160" y2="201" stroke="#EFC99C" strokeWidth="2.5" strokeLinecap="round" />
          <line x1="124" y1="165" x2="196" y2="165" stroke="#EFC99C" strokeWidth="2.5" strokeLinecap="round" />
          <circle cx="160" cy="165" r="10" fill="#B37049" stroke="#FAF5EE" strokeWidth="2" />
        </g>
      </g>
    </svg>
  );
}

export function SecureTransferDiagram() {
  const prefersReduced =
    typeof window !== "undefined" &&
    window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches;

  return (
    <div className="transfer-stage">
      <div className="transfer-nodes">
        <div className="transfer-node">
          <span className="pill-badge badge-plum">Step 1</span>
          <h4>Document Owner</h4>
          <p className="plum-muted small-text">
            Uploads private files and grants explicit VIEW or DOWNLOAD access by email.
          </p>
        </div>

        <div className="transfer-node transfer-node-vault">
          <span className="pill-badge badge-plum">Step 2</span>
          <h4>Secure Vault &amp; Policy</h4>
          <p className="plum-muted small-text">
            Private Supabase bucket, live PostgreSQL authorization, and SHA-256 audit log.
          </p>
        </div>

        <div className="transfer-node">
          <span className="pill-badge badge-plum">Step 3</span>
          <h4>Authorized Recipient</h4>
          <p className="plum-muted small-text">
            Views or downloads via server-proxied streams until immediately revoked.
          </p>
        </div>
      </div>

      <svg
        viewBox="0 0 800 96"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        className="transfer-svg-overlay"
        aria-label="Curved secure document transfer path with shield check"
      >
        <defs>
          <linearGradient id="curveGrad" x1="0%" y1="0%" x2="100%" y2="0%">
            <stop offset="0%" stopColor="#EFC99C" stopOpacity="0.35" />
            <stop offset="50%" stopColor="#B37049" stopOpacity="0.95" />
            <stop offset="100%" stopColor="#EFC99C" stopOpacity="0.35" />
          </linearGradient>
        </defs>

        <path
          id="trustvault-transfer-curve"
          d="M 110 72 Q 260 12, 400 48 T 690 72"
          stroke="url(#curveGrad)"
          strokeWidth="3"
          strokeDasharray="6 6"
          fill="none"
        />

        {/* Central Shield Emblem */}
        <g transform="translate(384, 28)">
          <rect x="0" y="0" width="32" height="32" rx="16" fill="#B37049" stroke="#EFC99C" strokeWidth="1.5" />
          <path d="M16 7L23 10V15.5C23 19.6 20 23.2 16 24.5C12 23.2 9 19.6 9 15.5V10L16 7Z" fill="#FAF5EE" />
          <path d="M13.5 15.8L15.3 17.6L18.8 14" stroke="#1A1124" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
        </g>

        {/* Moving Document Packet */}
        {!prefersReduced && (
          <g className="transfer-packet-dot">
            <rect x="-12" y="-14" width="24" height="28" rx="5" fill="#FAF5EE" stroke="#EFC99C" strokeWidth="2" />
            <line x1="-6" y1="-5" x2="6" y2="-5" stroke="#B37049" strokeWidth="2" strokeLinecap="round" />
            <line x1="-6" y1="1" x2="4" y2="1" stroke="#35251F" strokeWidth="2" strokeLinecap="round" />
            <line x1="-6" y1="7" x2="6" y2="7" stroke="#35251F" strokeOpacity="0.4" strokeWidth="2" strokeLinecap="round" />
            <animateMotion dur="4.2s" repeatCount="indefinite" rotate="auto">
              <mpath href="#trustvault-transfer-curve" />
            </animateMotion>
          </g>
        )}
      </svg>
    </div>
  );
}

export function FileTypeIcon({ mimeType }) {
  const isImage = mimeType === "image/png" || mimeType === "image/jpeg";
  const isPdf = mimeType === "application/pdf";

  return (
    <span className="file-icon-box" aria-hidden="true">
      {isImage ? (
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9">
          <rect x="3" y="4" width="18" height="16" rx="3" />
          <circle cx="8.5" cy="9.5" r="1.5" />
          <path d="M21 16l-5-5-6 6-2-2-5 5" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      ) : isPdf ? (
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9">
          <path d="M14 2H7a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V7z" />
          <path d="M14 2v5h5" />
          <path d="M8 15h8M8 11h4" strokeLinecap="round" />
        </svg>
      ) : (
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9">
          <path d="M14 2H7a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V7z" />
          <path d="M14 2v5h5" />
          <path d="M9 13h6M9 17h6" strokeLinecap="round" />
        </svg>
      )}
    </span>
  );
}

export function EmptyVaultIllustration() {
  return (
    <svg width="88" height="88" viewBox="0 0 96 96" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
      <rect x="12" y="14" width="72" height="68" rx="18" fill="#F0E4D6" stroke="#B37049" strokeOpacity="0.45" strokeWidth="2" />
      <rect x="24" y="26" width="48" height="44" rx="12" fill="#FAF5EE" stroke="#35251F" strokeOpacity="0.16" />
      <circle cx="48" cy="48" r="11" stroke="#B37049" strokeWidth="2.2" />
      <circle cx="48" cy="48" r="3.5" fill="#1A1124" />
      <path d="M48 37V41M48 55V59M37 48H41M55 48H59" stroke="#B37049" strokeWidth="1.8" strokeLinecap="round" />
    </svg>
  );
}

export function SecurityLockBanner({ message }) {
  if (!message) return null;
  return (
    <div className="security-lock-banner" role="status" aria-live="polite">
      <span className="lock-ring-pulse" aria-hidden="true">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none">
          <path
            className="lock-shackle-anim"
            d="M7 11V8a5 5 0 0 1 10 0v3"
            stroke="#EFC99C"
            strokeWidth="2.2"
            strokeLinecap="round"
          />
          <rect x="5" y="11" width="14" height="10" rx="3" fill="#B37049" stroke="#FAF5EE" strokeWidth="1.5" />
          <circle cx="12" cy="16" r="1.5" fill="#FAF5EE" />
        </svg>
      </span>
      <span>{message}</span>
    </div>
  );
}
