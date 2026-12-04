import { BrowserRouter, Link, Route, Routes } from "react-router-dom";

function InitialLanding() {
  return (
    <section className="status-card">
      <h1>TrustVault</h1>
      <p>
        Secure document-sharing workspace initialized. Core frontend routing,
        session-aware Axios client, and Plain CSS3 foundation are ready.
      </p>
    </section>
  );
}

function App() {
  return (
    <BrowserRouter>
      <div className="app-shell">
        <header className="topbar">
          <Link to="/" className="brand">
            TrustVault
          </Link>
        </header>
        <main className="main-container">
          <Routes>
            <Route path="/" element={<InitialLanding />} />
          </Routes>
        </main>
      </div>
    </BrowserRouter>
  );
}

export default App;
