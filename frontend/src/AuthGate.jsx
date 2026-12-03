import { useEffect, useState } from "react";
import App from "./App.jsx";
import { supabase } from "./supabaseClient.js";

function LoginScreen() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function handleSubmit(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    const { error: signInError } = await supabase.auth.signInWithPassword({ email: email.trim(), password });
    // On success nothing else is needed: onAuthStateChange in AuthGate swaps in the chat.
    // One vague message on purpose, so the form never reveals which emails have accounts.
    if (signInError) setError("Incorrect email or password, or this account has no access.");
    setBusy(false);
  }

  return (
    <div className="login-page">
      <form className="login-card" onSubmit={handleSubmit}>
        <div className="login-brand">Iris<span>.</span></div>
        <p className="login-sub">Sign in with the account you were invited with.</p>
        <label>Email
          <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" required autoFocus />
        </label>
        <label>Password
          <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" required />
        </label>
        {error && <p className="login-error" role="alert">{error}</p>}
        <button type="submit" disabled={busy}>{busy ? "Signing in..." : "Sign in"}</button>
        <p className="login-note">Access is by invitation only. Ask your supervisor if you need an account.</p>
      </form>
    </div>
  );
}

export default function AuthGate() {
  // undefined = still checking for a saved session, null = signed out, object = signed in
  const [session, setSession] = useState(undefined);

  useEffect(() => {
    if (!supabase) return undefined;
    supabase.auth.getSession().then(({ data }) => setSession(data.session));
    // Fires on sign-in, sign-out and automatic token refresh.
    const { data } = supabase.auth.onAuthStateChange((_event, newSession) => setSession(newSession));
    return () => data.subscription.unsubscribe();
  }, []);

  if (!supabase) {
    return <div className="login-page"><div className="login-card"><p className="login-error">
      Sign-in is not configured. Add VITE_SUPABASE_URL and VITE_SUPABASE_PUBLISHABLE_KEY to frontend/.env.local and restart the frontend.
    </p></div></div>;
  }
  if (session === undefined) return <div className="login-page" aria-busy="true" />;
  if (!session) return <LoginScreen />;
  return <App session={session} />;
}
