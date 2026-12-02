"use client";

import { useEffect, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { Eye, EyeOff, ShieldCheck, Sparkles } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { getSession, homeFor, isStaff, logout, saveSession, validateSession, watchSession, type LoginResponse, type Session } from "@/lib/auth";
import { passwordProblems } from "@/lib/staff";
import "../../auth.css";

export default function StaffChangePasswordPage() {
  const router = useRouter();
  const [session, setSession] = useState<Session | null>(null);
  const [checked, setChecked] = useState(false);
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");

  useEffect(() => watchSession(value => {
    setChecked(true);
    if (!value || !isStaff(value.user)) { router.replace("/staff/login"); return; }
    setSession(value);
  }), [router]);

  const problems = passwordProblems(next, session?.user.username ?? "", session?.user.full_name ?? "");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || !session) return;
    if (problems.length) { setMessage("New password needs " + problems.join("; ") + "."); return; }
    if (next !== confirm) { setMessage("The new passwords do not match."); return; }
    if (next === current) { setMessage("Choose a password different from your current one."); return; }
    setBusy(true); setMessage("");
    try {
      // apiRequest never attaches tokens to /auth/* routes, so send this one explicitly (refreshed if needed).
      const fresh = await validateSession();
      if (!fresh || fresh.id !== session.id) { router.replace("/staff/login"); return; }
      const data = await apiRequest<LoginResponse>("/api/v1/auth/staff/change-password", {
        method: "POST", body: JSON.stringify({ current_password: current, new_password: next }),
        headers: { Authorization: "Bearer " + fresh.access_token },
      });
      if (getSession()?.id !== session.id) return;
      saveSession(data, false);
      router.replace(homeFor(data.user));
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not change the password. Please try again.");
    } finally { setBusy(false); }
  }

  const forced = !!session?.user.must_change_password;
  return (
    <main className="auth-page staff-auth">
      <div className="auth-layout login-layout">
        <section className="auth-welcome">
          <div className="auth-welcome-content">
            <div className="auth-brand"><div className="brand-mark" aria-hidden="true"><Sparkles size={24} strokeWidth={2} /></div><span className="brand-name">Trialshopy</span></div>
            <h1>{forced ? "Set your password" : "Change your password"}</h1>
            <p>{forced ? "You signed in with a temporary password. Choose your own before using the staff portal." : "Changing your password signs you out on every other device."}</p>
          </div>
        </section>
        <section className="auth-form-panel">
          {!checked || !session ? <p role="status" style={{ color: "#AFA5C3" }}>Checking your session…</p> :
          <form className="auth-form" onSubmit={submit} noValidate>
            <span className="auth-chip"><ShieldCheck size={14} aria-hidden="true" /> Signed in as {session.user.username ?? session.user.full_name}</span>
            <h2>New password</h2>
            <p className="auth-subtitle">At least 12 characters, using three of: lowercase, uppercase, digits and symbols.</p>
            <fieldset disabled={busy} style={{ border: 0, padding: 0, margin: 0 }}>
              <div className="auth-field"><label htmlFor="current-password">{forced ? "Temporary password" : "Current password"}</label>
                <input id="current-password" type={show ? "text" : "password"} autoComplete="current-password" value={current} onChange={e => setCurrent(e.target.value)} required maxLength={128} /></div>
              <div className="auth-field"><label htmlFor="new-password">New password</label>
                <div className="password-wrap"><input id="new-password" type={show ? "text" : "password"} autoComplete="new-password" value={next} onChange={e => setNext(e.target.value)} aria-describedby="new-password-help" aria-invalid={!!next && problems.length > 0} required maxLength={128} />
                  <button type="button" className="password-toggle" onClick={() => setShow(!show)} aria-label={show ? "Hide passwords" : "Show passwords"}>{show ? <EyeOff size={20} /> : <Eye size={20} />}</button></div>
                <p id="new-password-help" className="auth-hint">{next ? (problems.length ? "Still needs: " + problems.join("; ") + "." : "Strong enough.") : "Avoid your username and name."}</p></div>
              <div className="auth-field"><label htmlFor="confirm-password">Confirm new password</label>
                <input id="confirm-password" type={show ? "text" : "password"} autoComplete="new-password" value={confirm} onChange={e => setConfirm(e.target.value)} required maxLength={128} /></div>
            </fieldset>
            <button className="auth-button" type="submit" disabled={busy}>{busy ? "Saving..." : "Save new password"}</button>
            {message && <p role="alert" className="auth-message">{message}</p>}
            <div className="auth-switch"><button type="button" className="auth-link" style={{ background: "none", border: 0, cursor: "pointer" }} onClick={async () => { await logout(); router.replace("/staff/login"); }}>Sign out</button></div>
          </form>}
        </section>
      </div>
    </main>
  );
}
