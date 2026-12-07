import { useState } from "react";
import type { FormEvent } from "react";

interface AuthScreenProps {
  busy: boolean;
  error: string | null;
  onSubmit: (mode: "login" | "register", username: string, password: string) => Promise<void>;
}

export function AuthScreen({ busy, error, onSubmit }: AuthScreenProps) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void onSubmit(mode, username.trim(), password);
  }

  return (
    <main className="auth-page">
      <div className="auth-card">
        <img alt="" className="brand-chip" src="/chip.svg" />
        <p className="section-kicker">The table is ready</p>
        <h1>Table Stakes</h1>
        <p className="muted">A shared game log. No wallet, no real money.</p>
        <div className="auth-tabs" role="tablist">
          <button aria-selected={mode === "login"} onClick={() => setMode("login")} role="tab" type="button">
            Log in
          </button>
          <button aria-selected={mode === "register"} onClick={() => setMode("register")} role="tab" type="button">
            Create account
          </button>
        </div>
        <form className="auth-form" onSubmit={submit}>
          <label htmlFor="username">Username</label>
          <input autoComplete="username" id="username" onChange={(event) => setUsername(event.target.value)} required value={username} />
          <label htmlFor="password">Password</label>
          <input
            autoComplete={mode === "login" ? "current-password" : "new-password"}
            id="password"
            onChange={(event) => setPassword(event.target.value)}
            required
            type="password"
            value={password}
          />
          {error && <p className="error-message" role="alert">{error}</p>}
          <button className="button button-gold button-wide" disabled={busy} type="submit">
            {busy ? "Please wait…" : mode === "login" ? "Log in" : "Create account"}
          </button>
        </form>
      </div>
    </main>
  );
}
