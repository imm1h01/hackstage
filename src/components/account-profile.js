"use client";

import { useState } from "react";
import { PencilSimpleIcon, UserCircleIcon } from "@phosphor-icons/react";
import { profileRoles } from "@/lib/profile-fields";
import { useAuth } from "./auth-provider";
import { ProfileForm, useWorkspaceProfile } from "./profile-provider";
import styles from "./account-profile.module.css";

function SavedProfile({ profile, save }) {
  const [editing, setEditing] = useState(null);
  const [notice, setNotice] = useState("");

  if (editing) return <section className={styles.card} aria-labelledby="edit-profile">
    <h2 id="edit-profile">Edit profile</h2>
    <ProfileForm key={editing.updatedAt} values={editing} submit={(fields) => save(fields, editing.updatedAt)}
      onCancel={() => setEditing(null)} onSaved={() => { setEditing(null); setNotice("Profile updated."); }}
      action="Save changes" />
  </section>;

  return <section className={styles.card} aria-labelledby="profile-details">
    <div className={styles.heading}>
      <h2 id="profile-details">Profile details</h2>
      <button type="button" className="secondary-button" onClick={() => { setNotice(""); setEditing(profile); }}>
        <PencilSimpleIcon size={16} aria-hidden="true" /> Edit profile
      </button>
    </div>
    <dl className={styles.details}>
      <div><dt>Display name</dt><dd>{profile.displayName}</dd></div>
      <div><dt>Industry role</dt><dd>{profileRoles[profile.workspaceRole]}</dd></div>
      <div><dt>Label or organization</dt><dd>{profile.organization || "—"}</dd></div>
      <div><dt>Primary market</dt><dd>{profile.primaryMarket || "—"}</dd></div>
    </dl>
    {notice && <p className="auth-notice" role="status">{notice}</p>}
  </section>;
}

export default function AccountProfile() {
  const { user } = useAuth();
  const { profile, status, message, retry, save } = useWorkspaceProfile();

  return <div className={styles.account} lang="en">
    <header className={styles.hero}>
      <UserCircleIcon size={54} weight="duotone" aria-hidden="true" />
      <div><h1>My Account</h1>{user?.email && <p>{user.email}</p>}</div>
    </header>
    {status === "ready" && <SavedProfile profile={profile} save={save} />}
    {status === "loading" && <p className={styles.card} role="status">Loading your profile…</p>}
    {status === "error" && <section className={styles.card} aria-labelledby="profile-unavailable">
      <h2 id="profile-unavailable">Profile unavailable</h2>
      <p className="auth-notice auth-notice--error" role="alert">{message}</p>
      <button className="secondary-button" type="button" onClick={retry}>Try again</button>
    </section>}
  </div>;
}
