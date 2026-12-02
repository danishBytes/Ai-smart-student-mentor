
"use client";

import { useState, type FormEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  Eye,
  EyeOff,
  KeyRound,
  ShieldCheck,
  UserCog,
  Users,
  Sparkles,
} from "lucide-react";
import { apiRequest } from "@/lib/api";
import { homeFor, saveSession, type LoginResponse } from "@/lib/auth";
import "../../auth.css";

const USERNAME = /^[a-z][a-z0-9._-]{2,49}$/;

export function StaffLoginForm() {
  const router = useRouter();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState("");
  const [recovery, setRecovery] = useState(false);
  const [invalid, setInvalid] = useState<{
    username?: boolean;
    password?: boolean;
  }>({});

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (loading) return;

    const name = username.trim().toLowerCase();
    const problems = {
      username: !USERNAME.test(name),
      password: !password,
    };

    setInvalid(problems);

    if (problems.username) {
      setMessage("Enter a valid staff username.");
      return;
    }

    if (problems.password) {
      setMessage("Enter your password.");
      return;
    }

    setLoading(true);
    setMessage("");

    try {
      const data = await apiRequest<LoginResponse>(
        "/api/v1/auth/staff/login",
        {
          method: "POST",
          body: JSON.stringify({ username: name, password }),
        }
      );

      // Staff sessions are never remembered across browser restarts.
      saveSession(data, false);
      setPassword("");
      router.replace(homeFor(data.user));
    } catch (error) {
      setMessage(
        error instanceof Error
          ? error.message
          : "Sign-in failed. Please try again."
      );
    } finally {
      setLoading(false);
    }
  }

  return (
    <form className="auth-form" onSubmit={submit} noValidate>
      <span className="auth-chip">
        <ShieldCheck size={14} aria-hidden="true" />
        Staff portal
      </span>

      <h2>Administration Login</h2>

      <p className="auth-subtitle">
        Sign in to access your staff account and manage your responsibilities.
      </p>

      <div className="auth-field">
        <label htmlFor="username">Username</label>
        <input
          id="username"
          name="username"
          type="text"
          placeholder="Enter your username"
          value={username}
          onChange={(e) => setUsername(e.target.value)}
          autoComplete="username"
          autoCapitalize="none"
          spellCheck={false}
          maxLength={50}
          aria-invalid={invalid.username || undefined}
          required
        />
      </div>

      <div className="auth-field">
        <label htmlFor="staff-password">Password</label>

        <div className="password-wrap">
          <input
            id="staff-password"
            name="password"
            type={show ? "text" : "password"}
            placeholder="Enter your password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete="current-password"
            maxLength={128}
            aria-invalid={invalid.password || undefined}
            required
          />

          <button
            type="button"
            className="password-toggle"
            onClick={() => setShow(!show)}
            aria-label={show ? "Hide password" : "Show password"}
          >
            {show ? <EyeOff size={20} /> : <Eye size={20} />}
          </button>
        </div>
      </div>

      <div className="flex items-center justify-end">
        <button
          type="button"
          className="auth-link text-sm"
          style={{ background: "none", border: 0, cursor: "pointer" }}
          aria-expanded={recovery}
          aria-controls="staff-recovery"
          onClick={() => setRecovery(!recovery)}
        >
          Forgot password?
        </button>
      </div>

      {recovery && (
        <div id="staff-recovery" className="auth-note" role="status">
          <strong>Staff passwords are not reset by email.</strong>
          <p>
            Faculty and administrators: ask your super administrator to issue a
            temporary password from the staff portal. You will choose a new one
            when you next sign in.
          </p>
          <p>
            Super administrators: run{" "}
            <code>python -m app.commands.staff_access reset-password</code> on
            the server.
          </p>
        </div>
      )}

      <button className="auth-button" type="submit" disabled={loading}>
        <KeyRound size={18} aria-hidden="true" />
        {loading ? "Signing in..." : "Sign in"}
      </button>

      {message && (
        <p role="alert" className="auth-message">
          {message}
        </p>
      )}

      <div className="auth-switch">
        Are you a learner?
        <br />
        <Link href="/login">Student sign-in</Link>
      </div>
    </form>
  );
}

export default function StaffLoginPage() {
  return (
    <main className="auth-page staff-auth">
      <div className="auth-layout login-layout">
        <section className="auth-welcome">
          <div className="auth-welcome-content">
            <Link href="/" className="auth-brand">
              <div className="brand-mark" aria-hidden="true">
                <Sparkles size={24} strokeWidth={2} />
              </div>
              <span className="brand-name">Trialshopy</span>
            </Link>

            <h1>Staff portal</h1>

            <p>
              Support learners, review academic evidence and manage the
              platform. Every access to learner data is recorded in the audit
              log.
            </p>

            <ul className="auth-points">
              <li>
                <Users size={18} aria-hidden="true" />
                Faculty see only the departments assigned to them
              </li>
              <li>
                <UserCog size={18} aria-hidden="true" />
                Administrators act within the permissions granted to them
              </li>
              <li>
                <ShieldCheck size={18} aria-hidden="true" />
                Accounts are created by authorised staff, never self-registered
              </li>
            </ul>
          </div>
        </section>

        <section className="auth-form-panel">
          <StaffLoginForm />
        </section>
      </div>
    </main>
  );
}
