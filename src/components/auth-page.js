"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import {
  ArrowRightIcon, EnvelopeSimpleIcon, EyeIcon, EyeSlashIcon, GoogleLogoIcon,
  LockKeyIcon, SparkleIcon, TargetIcon, WaveformIcon,
} from "@phosphor-icons/react";
import {
  createUserWithEmailAndPassword, sendPasswordResetEmail, signInWithEmailAndPassword, signInWithPopup,
} from "firebase/auth";
import { createGoogleProvider } from "@/lib/firebase";
import { authHref, platformDestination } from "@/lib/auth-routes";
import { setServerSession } from "@/lib/auth-session-client";
import { useAuth } from "./auth-provider";

const resetSent = "If an account exists for this address, you’ll receive a password reset link.";
const copy = {
  login: {
    title: "Welcome back.",
    description: "Sign in to VYBE.",
    action: "Sign in",
    switchText: "New to VYBE?",
    switchAction: "Create an account",
    switchMode: "register",
  },
  register: {
    title: "Create your account.",
    description: "Sign up with email or Google.",
    action: "Create account",
    switchText: "Already have an account?",
    switchAction: "Sign in",
    switchMode: "login",
  },
  reset: {
    title: "Forgot password?",
    description: "Enter your email to receive a password reset link.",
    action: "Send reset link",
    switchText: "Remember your password?",
    switchAction: "Back to sign in",
    switchMode: "login",
  },
};

const errors = {
  "auth/invalid-email": "Enter a valid email address.",
  "auth/invalid-credential": "The email or password is incorrect.",
  "auth/user-not-found": "The email or password is incorrect.",
  "auth/wrong-password": "The email or password is incorrect.",
  "auth/email-already-in-use": "An account with this email already exists.",
  "auth/weak-password": "Use at least six characters.",
  "auth/password-does-not-meet-requirements": "Your password does not meet the security requirements.",
  "auth/too-many-requests": "Too many attempts. Try again later.",
  "auth/user-disabled": "This account is disabled.",
  "auth/network-request-failed": "Could not connect. Check your internet connection and try again.",
  "auth/popup-closed-by-user": "The Google sign-in window was closed.",
  "auth/popup-blocked": "Allow pop-ups in your browser and try again.",
  "auth/cancelled-popup-request": "Google sign-in was canceled.",
  "auth/unauthorized-domain": "Google sign-in is unavailable on this domain.",
  "auth/operation-not-allowed": "This sign-in method is unavailable.",
  "auth/configuration-not-found": "Sign-in is currently unavailable.",
  "auth/account-exists-with-different-credential": "This email uses another sign-in method.",
};

function PasswordField({ name, label, register }) {
  const [visible, setVisible] = useState(false);
  const Icon = visible ? EyeSlashIcon : EyeIcon;
  return (
    <div className="auth-field">
      <label htmlFor={name}>{label}</label>
      <div className="auth-input">
        <LockKeyIcon size={18} weight="duotone" aria-hidden="true" />
        <input id={name} name={name} required type={visible ? "text" : "password"}
          autoComplete={register ? "new-password" : "current-password"} minLength={register ? 6 : undefined}
          placeholder={name === "confirmPassword" ? "Re-enter your password" : register ? "At least 6 characters" : "Enter your password"}
          aria-describedby={name === "password" && register ? "password-hint" : undefined} />
        <button type="button" className="icon-btn" onClick={() => setVisible(!visible)}
          aria-label={visible ? `Hide ${label.toLowerCase()}` : `Show ${label.toLowerCase()}`} aria-pressed={visible}>
          <Icon size={19} aria-hidden="true" />
        </button>
      </div>
      {name === "password" && register && <small className="auth-hint" id="password-hint">Use at least 6 characters.</small>}
    </div>
  );
}

function AccountArtwork() {
  return <aside className="account-art">
    <div className="account-art__copy">
      <p><WaveformIcon size={18} weight="bold" aria-hidden="true" /> THE BREAKOUT LAB</p>
      <h2>Hear what’s <em>next.</em></h2>
      <span>Find emerging artists and test your next release in Lab.</span>
    </div>
    <div className="account-art__scene" aria-hidden="true">
      <div className="account-art__orbit" />
      <div className="account-art__record"><span><SparkleIcon size={24} weight="fill" />vybe.</span></div>
      <div className="account-art__signal">
        <TargetIcon size={17} weight="duotone" /><span>TREND RADAR</span>
        <div>{[20, 45, 70, 38, 90, 62, 33, 54, 29, 42, 18].map((height, index) => (
          <i key={index} style={{ "--wave-height": `${height}%`, "--wave-delay": `${index * -.09}s` }} />
        ))}</div>
      </div>
    </div>
  </aside>;
}

export default function AuthPage({ mode, next }) {
  const { auth, status, user } = useAuth();
  const [pending, setPending] = useState(false);
  const [notice, setNotice] = useState(null);
  const submitting = useRef(false);
  const [attempt, setAttempt] = useState(0);
  const destination = platformDestination(next);
  const content = copy[mode];
  const isRegister = mode === "register";
  const isReset = mode === "reset";

  useEffect(() => {
    if (!user || isReset || submitting.current) return;
    let active = true;
    user.getIdToken().then(async (token) => {
      if (!active || auth.currentUser?.uid !== user.uid) return;
      await setServerSession(token);
      if (active && auth.currentUser?.uid === user.uid) window.location.replace(destination);
    }).catch(() => {
      if (active) setNotice({ error: true, message: "Could not open your VYBE session. Try again." });
    });
    return () => { active = false; };
  }, [auth, user, isReset, destination, attempt]);

  async function run(operation, { enterPlatform = false } = {}) {
    if (!auth || submitting.current) return;
    submitting.current = true;
    setPending(true);
    setNotice(null);
    try {
      const result = await operation();
      if (enterPlatform) {
        const signedInUser = result?.user ?? user;
        if (!signedInUser) throw new Error("session/unavailable");
        await setServerSession(await signedInUser.getIdToken());
        window.location.replace(destination);
        return;
      }
      if (isReset) setNotice({ message: resetSent });
    } catch (error) {
      if (isReset && error?.code === "auth/user-not-found") {
        setNotice({ message: resetSent });
      } else {
        const message = error?.message === "session/unavailable" ? "Could not open your VYBE session. Try again." : errors[error?.code];
        setNotice({ error: true, message: message ?? "Could not complete the request. Try again." });
      }
    } finally {
      submitting.current = false;
      setPending(false);
    }
  }

  function submit(event) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const email = String(data.get("email")).trim();
    const password = String(data.get("password") ?? "");

    if (isRegister && password !== data.get("confirmPassword")) {
      setNotice({ error: true, message: "The passwords do not match." });
      return;
    }
    if (isReset) {
      run(() => sendPasswordResetEmail(auth, email));
    } else {
      const authenticate = isRegister ? createUserWithEmailAndPassword : signInWithEmailAndPassword;
      run(() => authenticate(auth, email, password), { enterPlatform: true });
    }
  }

  return (
    <section className="auth-shell auth-shell--entry" aria-labelledby="auth-title" lang="en">
      <AccountArtwork />
      <div className="auth-panel">
        <header className="auth-heading">
          <h1 id="auth-title">{user && !isReset ? "Opening VYBE…" : content.title}</h1>
          <p>{(!user || isReset) && content.description}</p>
        </header>
        {status === "loading" && <p role="status" className="auth-notice">Checking your session…</p>}
        {status === "unavailable" && <p role="alert" className="auth-notice auth-notice--error">Sign-in is temporarily unavailable. Reload the page to try again.</p>}
        {user && !isReset ? (
          notice?.error && <button type="button" className="secondary-button" onClick={() => {
            setNotice(null);
            setAttempt((value) => value + 1);
          }}>Try again</button>
        ) : (
          <>
            <form className="auth-form" onSubmit={submit} aria-busy={pending}>
              <fieldset disabled={status !== "ready" || pending}>
                <div className="auth-field">
                  <label htmlFor="email">Email address</label>
                  <div className="auth-input">
                    <EnvelopeSimpleIcon size={18} weight="duotone" aria-hidden="true" />
                    <input type="email" name="email" id="email" autoComplete="email" required placeholder="name@example.com" />
                  </div>
                </div>
                {!isReset && <PasswordField name="password" label="Password" register={isRegister} />}
                {isRegister && <PasswordField name="confirmPassword" label="Confirm password" register />}
                {mode === "login" && <Link className="text-link auth-forgot" href={authHref({ mode: "reset", next })}>Forgot password?</Link>}
                <button type="submit" className="primary-button auth-submit">
                  {pending ? "Working…" : content.action} <ArrowRightIcon size={17} aria-hidden="true" />
                </button>
              </fieldset>
            </form>
            {!isReset && <>
              <div className="auth-divider" aria-hidden="true">or</div>
              <button type="button" className="secondary-button auth-google" disabled={status !== "ready" || pending}
                onClick={() => run(() => signInWithPopup(auth, createGoogleProvider()), { enterPlatform: true })}>
                <GoogleLogoIcon size={19} weight="bold" aria-hidden="true" /> Continue with Google
              </button>
            </>}
            <p className="auth-switch">{content.switchText} <Link href={authHref({ mode: content.switchMode, next })} className="text-link">{content.switchAction}</Link></p>
          </>
        )}
        {notice && <p className={`auth-notice${notice.error ? " auth-notice--error" : ""}`} role={notice.error ? "alert" : "status"}>{notice.message}</p>}
      </div>
    </section>
  );
}
