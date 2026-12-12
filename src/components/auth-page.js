"use client";

import Link from "next/link";
import { useRef, useState } from "react";
import {
  ArrowRightIcon, EnvelopeSimpleIcon, EyeIcon, EyeSlashIcon, GoogleLogoIcon,
  LockKeyIcon, SignOutIcon, SparkleIcon, TargetIcon, UserCircleIcon, WaveformIcon,
} from "@phosphor-icons/react";
import {
  createUserWithEmailAndPassword, sendPasswordResetEmail, signInWithEmailAndPassword, signInWithPopup,
} from "firebase/auth";
import { createGoogleProvider } from "@/lib/firebase";
import { authHref, platformDestination } from "@/lib/auth-routes";
import { endSession, setServerSession } from "@/lib/auth-session-client";
import { useAuth } from "./auth-provider";

const resetSent = "Dacă există un cont pentru această adresă, vei primi un link de resetare.";
const copy = {
  login: {
    title: "Bine ai revenit.",
    description: "Autentifică-te în contul tău VYBE.",
    action: "Autentifică-te",
    switchText: "Nu ai cont?",
    switchAction: "Înregistrează-te",
    switchMode: "register",
  },
  register: {
    title: "Creează-ți contul.",
    description: "Înregistrează-te cu e-mail sau cu un cont Google.",
    action: "Creează contul",
    switchText: "Ai deja un cont?",
    switchAction: "Autentifică-te",
    switchMode: "login",
  },
  reset: {
    title: "Ai uitat parola?",
    description: "Introdu e-mailul contului pentru a primi un link de resetare.",
    action: "Trimite linkul",
    switchText: "Ți-ai amintit parola?",
    switchAction: "Înapoi la autentificare",
    switchMode: "login",
  },
};

const errors = {
  "auth/invalid-email": "Adresa de e-mail nu este validă.",
  "auth/invalid-credential": "Adresa de e-mail sau parola este incorectă.",
  "auth/user-not-found": "Adresa de e-mail sau parola este incorectă.",
  "auth/wrong-password": "Adresa de e-mail sau parola este incorectă.",
  "auth/email-already-in-use": "Există deja un cont cu această adresă de e-mail.",
  "auth/weak-password": "Alege o parolă de cel puțin 6 caractere.",
  "auth/password-does-not-meet-requirements": "Parola nu îndeplinește cerințele de securitate ale contului.",
  "auth/too-many-requests": "Prea multe încercări. Încearcă din nou mai târziu.",
  "auth/user-disabled": "Contul este dezactivat.",
  "auth/network-request-failed": "Conexiunea cu Firebase a eșuat. Verifică internetul și încearcă din nou.",
  "auth/popup-closed-by-user": "Fereastra Google a fost închisă.",
  "auth/popup-blocked": "Permite ferestrele pop-up în browser și încearcă din nou.",
  "auth/cancelled-popup-request": "Autentificarea cu Google a fost anulată.",
  "auth/unauthorized-domain": "Domeniul aplicației trebuie autorizat în Firebase pentru conectarea cu Google.",
  "auth/operation-not-allowed": "Metoda de autentificare trebuie activată în Firebase.",
  "auth/configuration-not-found": "Proiectul Firebase nu are autentificarea configurată.",
  "auth/account-exists-with-different-credential": "Adresa folosește deja altă metodă de autentificare.",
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
          autoComplete={register ? "new-password" : "current-password"} minLength={register ? 6 : undefined} />
        <button type="button" className="icon-btn" onClick={() => setVisible(!visible)}
          aria-label={visible ? `Ascunde ${label.toLowerCase()}` : `Arată ${label.toLowerCase()}`} aria-pressed={visible}>
          <Icon size={19} aria-hidden="true" />
        </button>
      </div>
    </div>
  );
}

function AccountArtwork() {
  return <aside className="account-art">
    <div className="account-art__copy">
      <p><WaveformIcon size={18} weight="bold" aria-hidden="true" /> THE BREAKOUT LAB</p>
      <h2>Descoperă ce se aude <em>mâine.</em></h2>
      <span>Găsește artiști în ascensiune și testează următoarea lansare în Lab.</span>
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

export default function AuthPage({ mode, next, entry = false }) {
  const { auth, status, user } = useAuth();
  const [pending, setPending] = useState(false);
  const [notice, setNotice] = useState(null);
  const submitting = useRef(false);
  const content = copy[mode];
  const isRegister = mode === "register";
  const isReset = mode === "reset";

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
        window.location.replace(platformDestination(next));
        return;
      }
      if (isReset && !user) setNotice({ message: resetSent });
    } catch (error) {
      if (isReset && error?.code === "auth/user-not-found") {
        setNotice({ message: resetSent });
      } else {
        const message = error?.message === "session/unavailable" ? "Nu am putut deschide sesiunea VYBE. Încearcă din nou." : errors[error?.code];
        setNotice({ error: true, message: message ?? "Nu am putut finaliza cererea. Încearcă din nou." });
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
      setNotice({ error: true, message: "Parolele nu coincid." });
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
    <section className={entry ? "auth-shell auth-shell--entry" : "auth-shell"} aria-labelledby="auth-title" lang="ro">
      {entry && <AccountArtwork />}
      <div className="auth-panel">
        <header className="auth-heading">
          <h1 id="auth-title">{user ? "Contul meu" : content.title}</h1>
          <p>{user ? user.email || user.displayName : content.description}</p>
        </header>
        {status === "loading" && <p role="status" className="auth-notice">Se verifică sesiunea…</p>}
        {status === "unavailable" && <p role="alert" className="auth-notice auth-notice--error">Autentificarea Firebase este indisponibilă. Verifică setările aplicației și reîncarcă pagina.</p>}
        {user ? (
          <div className="auth-account-actions">
            {entry
              ? <button type="button" className="primary-button" disabled={pending} onClick={() => run(() => ({ user }), { enterPlatform: true })}>
                <UserCircleIcon size={19} aria-hidden="true" /> Continuă în platformă
              </button>
              : <Link href="/dashboard" className="primary-button"><UserCircleIcon size={19} aria-hidden="true" /> Mergi la dashboard</Link>}
            <button type="button" className="secondary-button" disabled={pending} onClick={() => run(async () => {
              await endSession(auth);
              window.location.replace(authHref());
            })}>
              <SignOutIcon size={18} aria-hidden="true" /> Deconectează-te
            </button>
          </div>
        ) : (
          <>
            <form className="auth-form" onSubmit={submit} aria-busy={pending}>
              <fieldset disabled={status !== "ready" || pending}>
                <div className="auth-field">
                  <label htmlFor="email">Adresă de e-mail</label>
                  <div className="auth-input">
                    <EnvelopeSimpleIcon size={18} weight="duotone" aria-hidden="true" />
                    <input type="email" name="email" id="email" autoComplete="email" required placeholder="nume@exemplu.ro" />
                  </div>
                </div>
                {!isReset && <PasswordField name="password" label="Parolă" register={isRegister} />}
                {isRegister && <PasswordField name="confirmPassword" label="Confirmă parola" register />}
                {mode === "login" && <Link className="text-link auth-forgot" href={authHref({ mode: "reset", next })}>Ai uitat parola?</Link>}
                <button type="submit" className="primary-button auth-submit">
                  {pending ? "Se procesează…" : content.action} <ArrowRightIcon size={17} aria-hidden="true" />
                </button>
              </fieldset>
            </form>
            {!isReset && <>
              <div className="auth-divider" aria-hidden="true">sau</div>
              <button type="button" className="secondary-button auth-google" disabled={status !== "ready" || pending}
                onClick={() => run(() => signInWithPopup(auth, createGoogleProvider()), { enterPlatform: true })}>
                <GoogleLogoIcon size={19} weight="bold" aria-hidden="true" /> Continuă cu Google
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
