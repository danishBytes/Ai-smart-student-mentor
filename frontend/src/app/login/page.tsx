"use client";

import { useState, FormEvent, Suspense } from "react";
import { Sparkles } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { apiRequest } from "@/lib/api";
import { homeFor, saveSession, type LoginResponse } from "@/lib/auth";
import { GoogleSignInButton as GoogleLogin } from "@/components/GoogleSignInButton";
import "./../auth.css";


function LoginForm() {
  const router = useRouter();
  const searchParams = useSearchParams();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [rememberMe, setRememberMe] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState("");
  const [success, setSuccess] = useState(false);
  const notice = searchParams.get("verified") === "true" ? "Email verified successfully! You can now login." : searchParams.get("registered") === "true" ? "Account created! Please verify your email before logging in." : "";

  async function handleLogin(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();

    setLoading(true);
    setMessage("");
    setSuccess(false);

    const cleanEmail = email.trim().toLowerCase();

    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(cleanEmail)) {
      setMessage("Please enter a valid email address.");
      setLoading(false);
      return;
    }

    if (!password) {
      setMessage("Please enter your password.");
      setLoading(false);
      return;
    }

    try {
      const data = await apiRequest<LoginResponse>(
        "/api/v1/auth/login",
        {
          method: "POST",
          body: JSON.stringify({
            email: cleanEmail,
            password,
          }),
        }
      );

      saveSession(data, rememberMe);

      // The dashboard gate checks the profile before rendering student content.
      router.replace(homeFor(data.user));

    } catch (error) {
      setMessage(
        error instanceof Error ? error.message : "Login failed. Please try again."
      );
    } finally {
      setLoading(false);
    }
  }

  async function handleGoogleLogin(credential: string) {
    setLoading(true);
    setMessage("");
    setSuccess(false);

    try {
      const data = await apiRequest<LoginResponse>(
        "/api/v1/auth/google",
        {
          method: "POST",
          body: JSON.stringify({
            id_token: credential,
          }),
        }
      );

      saveSession(data, rememberMe);

      router.replace(homeFor(data.user));
    } catch (error) {
      setMessage(
        error instanceof Error
          ? error.message
          : "Google login failed. Please try again."
      );
    } finally {
      setLoading(false);
    }
  }

  return (
    <form className="auth-form" onSubmit={handleLogin}>
      <h2>Login</h2>

      <p className="auth-subtitle">
        Sign in to pick up where you left off.
      </p>

      <div className="auth-field">
        <label htmlFor="email">Email</label>
        <input
          id="email"
          type="email"
          placeholder="Enter your email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          autoComplete="email"
          required
        />
      </div>

      <div className="auth-field">
        <label htmlFor="password">Password</label>

        <div className="password-wrap">
          <input
            id="password"
            type={showPassword ? "text" : "password"}
            placeholder="Enter your password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete="current-password"
            required
          />

          <button
            type="button"
            className="password-toggle"
            onClick={() => setShowPassword(!showPassword)}
            aria-label={showPassword ? "Hide password" : "Show password"}
          >
            {showPassword ? (
              <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" strokeWidth={1.5} stroke="currentColor" width="20" height="20">
                <path strokeLinecap="round" strokeLinejoin="round" d="M3.98 8.223A10.477 10.477 0 001.934 12C3.226 16.338 7.244 19.5 12 19.5c.993 0 1.953-.138 2.863-.395M6.228 6.228A10.45 10.45 0 0112 4.5c4.756 0 8.773 3.162 10.065 7.498a10.523 10.523 0 01-4.293 5.774M6.228 6.228L3 3m3.228 3.228l3.65 3.65m7.894 7.894L21 21m-3.228-3.228l-3.65-3.65m0 0a3 3 0 10-4.243-4.243m4.242 4.242L9.88 9.88" />
              </svg>
            ) : (
              <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" strokeWidth={1.5} stroke="currentColor" width="20" height="20">
                <path strokeLinecap="round" strokeLinejoin="round" d="M2.036 12.322a1.012 1.012 0 010-.639C3.423 7.51 7.36 4.5 12 4.5c4.638 0 8.573 3.007 9.963 7.178.07.207.07.431 0 .639C20.577 16.49 16.64 19.5 12 19.5c-4.638 0-8.573-3.007-9.963-7.178z" />
                <path strokeLinecap="round" strokeLinejoin="round" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
              </svg>
            )}
          </button>
        </div>
      </div>

      <div className="flex items-center justify-between mb-6">
        <label className="flex items-center gap-2 cursor-pointer">
          <input
            type="checkbox"
            checked={rememberMe}
            onChange={(e) => setRememberMe(e.target.checked)}
            className="h-4 w-4 accent-[#9b8afb]"
          />
          <span className="text-sm text-[#a9a6c9]">Remember me</span>
        </label>

        <Link
          href="/forgot-password"
          className="auth-link text-sm"
        >
          Forgot password?
        </Link>
      </div>

      <button className="auth-button" type="submit" disabled={loading}>
        {loading ? "Signing in..." : "Login"}
      </button>

      {/* ================= GOOGLE LOGIN CUSTOM BUTTON ================= */}
      <div className="auth-divider">Or continue with</div>

      <div style={{ display: "flex", justifyContent: "center", width: "100%" }}>
        <GoogleLogin
          onSuccess={(credentialResponse) => {
            if (credentialResponse.credential) {
              handleGoogleLogin(credentialResponse.credential);
            } else {
              setMessage("Google sign-in didn’t finish. Please try again.");
            }
          }}
          onError={() => {
            setMessage("Google Sign-In failed. Please try again.");
          }}
                    type="standard"
                    theme="filled_black"
                    size="large"
                    shape="rectangular"
                    text="continue_with"
                    width={320}
                  /></div>

      {(message || notice) && (
        <p
          role="alert"
          className={`auth-message ${(success || (!message && notice)) ? "success" : ""}`}
          style={{ marginTop: "12px" }}
        >
          {message || notice}
        </p>
      )}

      <div className="auth-switch" style={{ marginTop: "24px" }}>
        Don&apos;t have an account?
        <br />
        <Link href="/register">Create Account</Link>
        <br />
        <span className="text-xs">Faculty or administrator? <Link href="/staff/login">Staff sign-in</Link></span>
      </div>
    </form>
  );
}

export default function LoginPage() {
  return (
    <main className="auth-page">
      <div className="auth-layout login-layout">
        <section className="auth-welcome">
          <div className="auth-welcome-content">
            <div className="auth-brand">
              <div className="brand-mark" aria-hidden="true"><Sparkles size={24} strokeWidth={2} /></div>
              <span className="brand-name">Trialshopy</span>
            </div>

            <h1>Welcome back.</h1>

            <p>
              Your learning journey continues here.
              Sign in to explore your personalized
              AI mentor and academic roadmap.
            </p>
          </div>
        </section>

        <section className="auth-form-panel">
          <Suspense
            fallback={
              <div
                className="auth-form"
                style={{
                  display: "flex",
                  justifyContent: "center",
                  alignItems: "center",
                  minHeight: "400px",
                }}
              >
                <p style={{ color: "#AFA5C3", fontSize: "15px" }}>
                  Loading...
                </p>
              </div>
            }
          >
            <LoginForm />
          </Suspense>
        </section>
      </div>
    </main>
  );
}
