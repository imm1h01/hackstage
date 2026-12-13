"use client";

import { createContext, useContext, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { getDatabase, onValue, ref, runTransaction, serverTimestamp } from "firebase/database";
import { ArrowRightIcon, SignOutIcon, SparkleIcon } from "@phosphor-icons/react";
import { authHref } from "@/lib/auth-routes";
import { clearServerSession, endSession } from "@/lib/auth-session-client";
import { isProfileComplete, profileFields, profileLimits, profileRoles } from "@/lib/profile-fields";
import { LABEL_COUNTRY_COOKIE, labelCountryOf } from "@/lib/label-market";
import { useAuth } from "./auth-provider";
import styles from "./account-profile.module.css";

const pendingProfile = { status: "loading" };
const ProfileContext = createContext(pendingProfile);

async function checkPrivateReads(signal) {
  const response = await fetch("/api/profile/privacy", { cache: "no-store", signal });
  if (!response.ok) throw new Error(response.status === 401 ? "profile/session" : "profile/unavailable");
  const { privacy } = await response.json();
  if (privacy === "public") throw new Error("profile/public");
  if (privacy !== "private") throw new Error("profile/unavailable");
}

function errorText(error) {
  if (error?.message === "profile/public") return "Profiles are unavailable until private access rules are published in Firebase.";
  if (/permission.denied/i.test(error?.code ?? error?.message ?? "")) return "Firebase denied access to your profile. Check the database rules.";
  if (error?.message === "profile/session") return "Your session has changed. Please sign in again.";
  return "Your profile is temporarily unavailable. Please try again.";
}

export function useWorkspaceProfile() {
  return useContext(ProfileContext);
}

function ProfileSignOut({ auth }) {
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  async function logout() {
    setBusy(true);
    setFailed(false);
    try {
      if (auth) await endSession(auth);
      else await clearServerSession();
      window.location.replace(authHref());
    } catch {
      setBusy(false);
      setFailed(true);
    }
  }
  return <>
    <button className="secondary-button" type="button" disabled={busy} onClick={logout}>
      <SignOutIcon size={17} aria-hidden="true" /> Log out
    </button>
    {failed && <p className="auth-notice auth-notice--error" role="alert">Could not log out. Please try again.</p>}
  </>;
}

export function ProfileForm({ values, submit, onSaved, onCancel, action }) {
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const pending = useRef(false);

  async function save(event) {
    event.preventDefault();
    if (pending.current) return;
    const input = Object.fromEntries(new FormData(event.currentTarget));
    pending.current = true;
    setSaving(true);
    setError("");
    try {
      await submit(profileFields(input));
      onSaved?.();
    } catch (failure) {
      setError(failure.message);
    } finally {
      pending.current = false;
      setSaving(false);
    }
  }

  return <form className={styles.form} onSubmit={save} aria-busy={saving}>
    <fieldset className={styles.fields} disabled={saving}>
      <label>Display name<input name="displayName" autoComplete="nickname" defaultValue={values.displayName}
        required minLength={2} maxLength={profileLimits.displayName} /></label>
      <label>Industry role<select name="workspaceRole" required defaultValue={values.workspaceRole ?? ""}>
        <option value="" disabled>Select a role</option>
        {Object.entries(profileRoles).map(([value, name]) => <option value={value} key={value}>{name}</option>)}
      </select></label>
      <label>Label or organization<input name="organization" autoComplete="organization" required
        defaultValue={values.organization ?? ""} maxLength={profileLimits.organization} /></label>
      <label>Primary market<input name="primaryMarket" placeholder="e.g. Romania" required
        defaultValue={values.primaryMarket ?? ""} maxLength={profileLimits.primaryMarket} /></label>
      <div className={styles.actions}>
        <button className="primary-button" type="submit">{saving ? "Saving…" : action}<ArrowRightIcon size={17} aria-hidden="true" /></button>
        {onCancel && <button className="secondary-button" type="button" onClick={onCancel}>Cancel</button>}
      </div>
    </fieldset>
    {error && <p className="auth-notice auth-notice--error" role="alert">{error}</p>}
  </form>;
}

function FirstProfile({ user, auth, profile, save }) {
  const dialog = useRef(null);
  useEffect(() => {
    const node = dialog.current;
    if (!node.open) node.showModal();
    return () => { if (node.open) node.close(); };
  }, []);

  return <dialog ref={dialog} className={styles.dialog} lang="en" aria-labelledby="profile-setup-title"
    aria-describedby="profile-setup-description" onCancel={(event) => event.preventDefault()}>
    <div className={styles.kicker}><SparkleIcon size={18} weight="fill" aria-hidden="true" /> WELCOME TO VYBE</div>
    <h1 id="profile-setup-title">{profile ? "Complete your profile" : "Set up your profile"}</h1>
    <p id="profile-setup-description">All fields are required. You can edit them later in My Account.</p>
    <ProfileForm values={profile ?? { displayName: user.displayName?.slice(0, profileLimits.displayName) ?? "" }}
      submit={(fields) => save(fields, profile?.updatedAt ?? null)} action="Save and continue" />
    <div className={styles.actions}><ProfileSignOut auth={auth} /></div>
  </dialog>;
}

function storeLabelCountry(country) {
  const secure = window.location.protocol === "https:" ? "; secure" : "";
  document.cookie = country
    ? `${LABEL_COUNTRY_COOKIE}=${country}; path=/; max-age=31536000; samesite=lax${secure}`
    : `${LABEL_COUNTRY_COOKIE}=; path=/; max-age=0; samesite=lax${secure}`;
}

/**
 * A label signs only artists from its primary market. Server-rendered artist lists read that country from a cookie,
 * so the cookie follows the profile and the page reloads its data when the market changes.
 */
function useLabelCountryCookie(state) {
  const router = useRouter();
  const country = state.status === "ready" ? labelCountryOf(state.profile) : undefined;
  useEffect(() => {
    if (country === undefined) return;
    const prefix = LABEL_COUNTRY_COOKIE + "=";
    const current = document.cookie.split("; ").find((item) => item.startsWith(prefix))?.slice(prefix.length) || null;
    if (current === country) return;
    storeLabelCountry(country);
    router.refresh();
  }, [country, router]);
}

export default function WorkspaceProfileProvider({ uid, children }) {
  const { auth, status, user } = useAuth();
  const app = user?.uid === uid ? auth?.app : null;
  const sessionError = status !== "loading" && !app;
  const [state, setState] = useState(pendingProfile);
  const [attempt, setAttempt] = useState(0);
  useLabelCountryCookie(state);

  useEffect(() => {
    if (!app) return;
    const controller = new AbortController();
    let unsubscribe;
    const timeout = setTimeout(() => {
      if (!controller.signal.aborted) setState({ status: "error", message: errorText() });
    }, 10000);

    checkPrivateReads(controller.signal)
      .then(() => {
        if (controller.signal.aborted) return;
        const path = ref(getDatabase(app), `profiles/${uid}`);
        unsubscribe = onValue(path, (snapshot) => {
          clearTimeout(timeout);
          if (controller.signal.aborted) return;
          const profile = snapshot.val();
          setState({ status: isProfileComplete(profile) ? "ready" : "setup", profile });
        }, (error) => {
          clearTimeout(timeout);
          if (!controller.signal.aborted) setState({ status: "error", message: errorText(error) });
        });
      })
      .catch((error) => {
        clearTimeout(timeout);
        if (!controller.signal.aborted) setState({ status: "error", message: errorText(error) });
      });

    return () => {
      controller.abort();
      clearTimeout(timeout);
      unsubscribe?.();
    };
  }, [app, uid, attempt]);

  async function save(fields, expectedUpdate) {
    if (auth?.currentUser?.uid !== uid) throw new Error(errorText(new Error("profile/session")));
    let result;
    try {
      await checkPrivateReads(AbortSignal.timeout(8000));
      if (auth.currentUser?.uid !== uid) throw new Error("profile/session");
      result = await runTransaction(ref(getDatabase(app), `profiles/${uid}`), (current) => {
        const revision = current?.updatedAt ?? null;
        if (revision !== expectedUpdate || (expectedUpdate === null && current !== null)) return undefined;
        return { ...fields, createdAt: current?.createdAt ?? serverTimestamp(), updatedAt: serverTimestamp() };
      }, { applyLocally: false });
    } catch (error) {
      throw new Error(errorText(error));
    }
    if (!result.committed) throw new Error("Your profile changed in another tab. Reopen the form and try again.");
  }

  function retry() {
    setState(pendingProfile);
    setAttempt((value) => value + 1);
  }

  const needsSetup = app && user && state.status === "setup";
  return <ProfileContext.Provider value={app ? { ...state, save, retry } : pendingProfile}>
    <div hidden={status === "loading" || sessionError || !!needsSetup}>{children}</div>
    {status === "loading" && <div className={styles.waiting} lang="en" role="status">Checking your session…</div>}
    {sessionError && <div className={styles.waiting} lang="en">
      <p role="alert">Could not verify your session.</p><ProfileSignOut auth={auth} />
    </div>}
    {needsSetup && <FirstProfile key={state.profile?.updatedAt ?? "new"} user={user} auth={auth} profile={state.profile} save={save} />}
  </ProfileContext.Provider>;
}
