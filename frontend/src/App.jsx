import { useEffect, useMemo, useRef, useState } from "react";
import { clearAuth, fetchMatches, getStoredAuth, login, saveAuth, signup } from "./api.js";

const MATCH_ID = "demo";

function getBadgeInfo(ball) {
  if (ball.isWicket) return { label: "W", cls: "wicket" };
  if (ball.extraType === "wide") return { label: "WD", cls: "extra" };
  if (ball.extraType === "noball") return { label: "NB", cls: "extra" };
  if (ball.batterRuns === 4) return { label: "4", cls: "four" };
  if (ball.batterRuns === 6) return { label: "6", cls: "six" };
  return { label: String(ball.runs), cls: "" };
}

function AuthModal({ onClose, onSuccess }) {
  const [mode, setMode] = useState("login");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const data =
        mode === "signup"
          ? await signup({ name, email, password })
          : await login({ email, password });
      saveAuth(data.token, data.user);
      onSuccess(data.user);
      onClose();
    } catch (err) {
      setError(err.message || "Authentication failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="auth-title">
      <div className="modal">
        <div className="modal-header">
          <h2 id="auth-title" className="modal-title">
            {mode === "login" ? "Welcome Back" : "Join the Stands"}
          </h2>
          <button type="button" className="btn" onClick={onClose} aria-label="Close">
            Close
          </button>
        </div>

        <div className="tabs">
          <button
            type="button"
            className={`tab ${mode === "login" ? "active" : ""}`}
            onClick={() => {
              setMode("login");
              setError("");
            }}
          >
            Log In
          </button>
          <button
            type="button"
            className={`tab ${mode === "signup" ? "active" : ""}`}
            onClick={() => {
              setMode("signup");
              setError("");
            }}
          >
            Sign Up
          </button>
        </div>

        <form className="form" onSubmit={handleSubmit}>
          {mode === "signup" && (
            <div className="field">
              <label htmlFor="auth-name">Name</label>
              <input
                id="auth-name"
                type="text"
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Your display name"
              />
            </div>
          )}

          <div className="field">
            <label htmlFor="auth-email">Email</label>
            <input
              id="auth-email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="fan@example.com"
            />
          </div>

          <div className="field">
            <label htmlFor="auth-password">Password</label>
            <input
              id="auth-password"
              type="password"
              required
              minLength={mode === "signup" ? 6 : 1}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
            />
          </div>

          {error && (
            <div className="error-msg" role="alert">
              {error}
            </div>
          )}

          <button type="submit" className="btn btn-primary" disabled={busy}>
            {busy ? "Please wait..." : mode === "login" ? "Log In" : "Create Account"}
          </button>
        </form>
      </div>
    </div>
  );
}

export default function App() {
  const [user, setUser] = useState(() => getStoredAuth().user);
  const [showAuth, setShowAuth] = useState(false);
  const [match, setMatch] = useState({
    id: MATCH_ID,
    title: "Crimson Lions vs Golden Hawks",
  });
  const [balls, setBalls] = useState([]);
  const [connStatus, setConnStatus] = useState("reconnecting"); // "live" | "reconnecting" | "offline"
  const lastSeqRef = useRef(0);
  const seenSeqRef = useRef(new Set());

  // Load match metadata
  useEffect(() => {
    fetchMatches()
      .then((data) => {
        const found = (data.matches || []).find((m) => m.id === MATCH_ID);
        if (found) setMatch(found);
      })
      .catch(() => {
        // Keep default title if metadata request fails
      });
  }, []);

  // WebSocket with auto-reconnect using last seen seq
  useEffect(() => {
    let ws = null;
    let reconnectTimer = null;
    let attempt = 0;
    let unmounted = false;

    function connect() {
      if (unmounted) return;
      setConnStatus("reconnecting");

      const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
      const url = `${proto}//${window.location.host}/ws?matchId=${MATCH_ID}&since=${lastSeqRef.current}`;
      ws = new WebSocket(url);

      ws.onopen = () => {
        attempt = 0;
        setConnStatus("live");
      };

      ws.onmessage = (event) => {
        try {
          const msg = JSON.parse(event.data);
          if (msg.type !== "ball") return;
          const seq = Number(msg.seq);
          if (seenSeqRef.current.has(seq)) return;
          seenSeqRef.current.add(seq);
          if (seq > lastSeqRef.current) lastSeqRef.current = seq;
          setBalls((prev) => [...prev, msg]);
        } catch {
          // Ignore malformed payloads
        }
      };

      ws.onerror = () => {
        setConnStatus("offline");
      };

      ws.onclose = () => {
        if (unmounted) return;
        setConnStatus("reconnecting");
        const delay = Math.min(1000 * 2 ** attempt, 10000);
        attempt += 1;
        reconnectTimer = setTimeout(connect, delay);
      };
    }

    connect();

    return () => {
      unmounted = true;
      if (reconnectTimer) clearTimeout(reconnectTimer);
      if (ws) ws.close();
    };
  }, []);

  // Scoreboard computed from the latest innings only
  const scoreboard = useMemo(() => {
    if (balls.length === 0) {
      return { innings: 1, runs: 0, wickets: 0, overs: "0.0", runRate: "0.00" };
    }
    const currentInnings = balls[balls.length - 1].innings;
    const inningsBalls = balls.filter((b) => b.innings === currentInnings);
    const runs = inningsBalls.reduce((sum, b) => sum + Number(b.runs || 0), 0);
    const wickets = inningsBalls.filter((b) => b.isWicket).length;
    const legalBalls = inningsBalls.filter((b) => b.isLegal).length;
    const overs = `${Math.floor(legalBalls / 6)}.${legalBalls % 6}`;
    const runRate = legalBalls > 0 ? (runs / (legalBalls / 6)).toFixed(2) : "0.00";
    return { innings: currentInnings, runs, wickets, overs, runRate };
  }, [balls]);

  const recentBalls = useMemo(() => [...balls].reverse().slice(0, 40), [balls]);

  function handleLogout() {
    clearAuth();
    setUser(null);
  }

  return (
    <div className="app-shell">
      <header className="header">
        <div className="brand">
          <span className="brand-title">Snitch Score</span>
          <span className="brand-sub">Real-time Match Centre</span>
        </div>

        <div className="header-actions">
          <span className={`status-pill ${connStatus}`} aria-live="polite">
            <span className="status-dot" aria-hidden="true" />
            {connStatus === "live"
              ? "Live"
              : connStatus === "reconnecting"
                ? "Reconnecting..."
                : "Offline"}
          </span>

          {user ? (
            <>
              <span className="user-chip">
                {user.name} ({user.role})
              </span>
              <button type="button" className="btn" onClick={handleLogout}>
                Sign Out
              </button>
            </>
          ) : (
            <button type="button" className="btn btn-primary" onClick={() => setShowAuth(true)}>
              Log In / Sign Up
            </button>
          )}
        </div>
      </header>

      <main>
        <section className="card scoreboard" aria-label="Live scoreboard">
          <div className="match-meta">
            <h1 className="match-title">{match.title}</h1>
            <span className="innings-tag">Innings {scoreboard.innings}</span>
          </div>

          <div className="score-row">
            <div className="score-main">
              {scoreboard.runs}/{scoreboard.wickets}
            </div>

            <div className="score-stats">
              <div className="stat">
                <span className="stat-label">Overs</span>
                <span className="stat-value">{scoreboard.overs}</span>
              </div>
              <div className="stat">
                <span className="stat-label">Run Rate</span>
                <span className="stat-value">{scoreboard.runRate}</span>
              </div>
            </div>
          </div>
        </section>

        <section className="card" aria-label="Ball by ball feed">
          <h2 className="section-heading">
            <span>Ball-by-Ball</span>
            <span className="seq-hint">Last seq: {lastSeqRef.current}</span>
          </h2>

          {recentBalls.length === 0 ? (
            <div className="empty-state">
              {connStatus === "live"
                ? "Waiting for the next delivery..."
                : "Connecting to live feed..."}
            </div>
          ) : (
            <ul className="ball-list">
              {recentBalls.map((ball) => {
                const badge = getBadgeInfo(ball);
                return (
                  <li className="ball-item" key={ball.seq}>
                    <div className={`ball-badge ${badge.cls}`}>{badge.label}</div>
                    <div className="ball-body">
                      <div className="ball-top">
                        <span>
                          <span className="ball-over">
                            {ball.over}.{ball.ballInOver}
                          </span>{" "}
                          · Inn {ball.innings} · {ball.bowler} to {ball.batter}
                        </span>
                        <span>#{ball.seq}</span>
                      </div>
                      <p className="ball-commentary">{ball.commentary}</p>
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </section>
      </main>

      {showAuth && (
        <AuthModal onClose={() => setShowAuth(false)} onSuccess={(u) => setUser(u)} />
      )}
    </div>
  );
}
