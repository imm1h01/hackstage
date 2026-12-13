"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import {
  ArrowUpRightIcon, BuildingsIcon, ChartLineUpIcon, CompassIcon, FlaskIcon,
  GlobeHemisphereWestIcon, HouseIcon, ListIcon, MagnifyingGlassIcon, ScalesIcon, SignInIcon,
  SignOutIcon, SparkleIcon, TargetIcon, TrendUpIcon, TrophyIcon, UserCircleIcon, UsersThreeIcon, XIcon,
} from "@phosphor-icons/react";
import { useAuth } from "./auth-provider";
import { useArtistSelection } from "./artist-selection";
import { useWorkspaceProfile } from "./profile-provider";
import { ThemeToggle } from "./workspace-theme";
import { selectedArtistHref } from "@/lib/intelligence-values";
import { endSession } from "@/lib/auth-session-client";

const breakout = [
  { href: "/dashboard", label: "Overview", icon: HouseIcon },
  { href: "/discover", label: "Discover", icon: CompassIcon },
  { href: "/radar", label: "Trend Radar", icon: TargetIcon },
  { href: "/rankings", label: "Rankings", icon: TrophyIcon },
  { href: "/compare", label: "Compare Artists", icon: ScalesIcon },
  { href: "/forecast", label: "Forecast", icon: ChartLineUpIcon },
  { href: "/market", label: "Market", icon: GlobeHemisphereWestIcon },
  { href: "/recommendations", label: "Recommendations", icon: SparkleIcon },
];

const lab = [
  { href: "/lab", label: "Lab Overview", icon: FlaskIcon },
  { href: "/label", label: "Label Simulator", icon: BuildingsIcon },
  { href: "/studio", label: "AI Studio", icon: SparkleIcon },
  { href: "/recruitment", label: "Recruitment", icon: UsersThreeIcon },
];

const account = { href: "/cont", label: "My Account", icon: UserCircleIcon };

function isActive(pathname, href) {
  return pathname === href || pathname.startsWith(href + "/");
}

function workspaceFor(pathname) {
  return lab.some(({ href }) => isActive(pathname, href)) ? "lab" : "breakout";
}

function Brand() {
  return <span className="brand"><span className="brand-symbol" aria-hidden="true">✦</span><strong>vybe<span>.</span></strong></span>;
}

function WorkspaceLink({ item, pathname, onClick, className }) {
  const { href, label, icon: Icon } = item;
  const selection = useArtistSelection();
  const active = isActive(pathname, href);
  return <Link href={selectedArtistHref(href, selection?.artist)} prefetch={false} title={label} aria-label={label} aria-current={active ? "page" : undefined}
    className={className} onClick={onClick}>
    <Icon size={18} weight={active ? "fill" : "duotone"} aria-hidden="true" /><span>{label}</span>
  </Link>;
}

function WorkspaceSearch() {
  const router = useRouter();
  const dialog = useRef(null);
  const input = useRef(null);
  const [query, setQuery] = useState("");
  const needle = query.trim().toLowerCase();
  const matches = needle ? [...breakout, ...lab].filter(({ label }) => label.toLowerCase().includes(needle)) : breakout.slice(0, 4);

  function show() {
    if (!dialog.current?.open) {
      dialog.current?.showModal();
      input.current?.focus();
    }
  }

  useEffect(() => {
    function onKey(event) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        show();
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  function search(event) {
    event.preventDefault();
    if (!needle) return;
    dialog.current.close();
    router.push(`/discover?q=${encodeURIComponent(query.trim())}#artist-search`);
  }

  return <>
    <button type="button" className="icon-btn workspace-search-trigger" onClick={show} aria-label="Search workspace"
      aria-haspopup="dialog" title="Search (Ctrl or Cmd + K)"><MagnifyingGlassIcon size={20} /></button>
    <dialog ref={dialog} className="workspace-search" aria-labelledby="workspace-search-title" onClose={() => setQuery("")}>
      <header><h2 id="workspace-search-title">Search workspace</h2><button type="button" className="icon-btn" aria-label="Close search"
        onClick={() => dialog.current.close()}><XIcon size={20} /></button></header>
      <form className="search-field" onSubmit={search}>
        <MagnifyingGlassIcon size={19} aria-hidden="true" />
        <input ref={input} name="q" value={query} type="search" aria-label="Search artists or pages"
          placeholder="Search artists or pages…" maxLength={100} onChange={(event) => setQuery(event.target.value)} />
      </form>
      {needle && <button className="workspace-search-item" type="button" onClick={search}>
        <CompassIcon size={18} /> <span>Search artists for “{query.trim()}”</span> <ArrowUpRightIcon size={15} />
      </button>}
      {!!matches.length && <ul aria-label="Pages">{matches.map(({ href, label, icon: Icon }) => (
        <li key={href}><Link className="workspace-search-item" href={href} onClick={() => dialog.current.close()}><Icon size={18} weight="duotone" /><span>{label}</span><ArrowUpRightIcon size={15} /></Link></li>
      ))}</ul>}
    </dialog>
  </>;
}

export function SiteHeader() {
  const [open, setOpen] = useState(false);
  const [signingOut, setSigningOut] = useState(false);
  const [signOutError, setSignOutError] = useState(false);
  const menuButton = useRef(null);
  const { auth, user, status } = useAuth();
  const pathname = usePathname();
  const workspace = workspaceFor(pathname);
  const mobileItems = workspace === "lab" ? lab : breakout;

  async function logout() {
    if (!auth || signingOut) return;
    setSigningOut(true);
    setSignOutError(false);
    try {
      await endSession(auth);
      window.location.replace("/");
    } catch {
      setSignOutError(true);
    } finally {
      setSigningOut(false);
    }
  }

  return (
    <header className="site-header" onKeyDown={(event) => {
      if (event.key === "Escape" && open && !event.defaultPrevented) {
        setOpen(false);
        menuButton.current?.focus();
      }
    }}>
      <nav className="site-nav workspace-nav" aria-label="Main navigation">
        <Link href="/dashboard" className="site-nav__brand" aria-label="VYBE dashboard" onClick={() => setOpen(false)}><Brand /></Link>
        <div className="site-nav__dock workspace-switch" aria-label="Workspaces">
          <Link href="/dashboard" onClick={() => setOpen(false)} aria-current={workspace === "breakout" ? "true" : undefined}>
            <TrendUpIcon size={17} weight="bold" aria-hidden="true" /> Breakout
          </Link>
          <Link href="/lab" onClick={() => setOpen(false)} aria-current={workspace === "lab" ? "true" : undefined}>
            <FlaskIcon size={17} weight="duotone" aria-hidden="true" /> Lab
          </Link>
        </div>
        <div className="site-nav__actions">
          <WorkspaceSearch />
          <ThemeToggle />
          {status === "loading" ? <span className="account-slot" aria-hidden="true" /> : user ? (
            <button type="button" className="site-nav__auth" aria-label="Log out" onClick={logout} disabled={signingOut}>
              <SignOutIcon size={17} weight="duotone" aria-hidden="true" /><span>{signingOut ? "Logging out…" : "Log out"}</span>
            </button>
          ) : <Link className="site-nav__auth" href="/autentificare" aria-label="Sign in" onClick={() => setOpen(false)}>
            <SignInIcon size={17} weight="duotone" aria-hidden="true" /><span>Sign in</span>
          </Link>}
          <button ref={menuButton} type="button" className="icon-btn site-nav__menu" onClick={() => setOpen(!open)}
            aria-label={open ? "Close menu" : "Open menu"} aria-controls="mobile-menu" aria-expanded={open}>
            {open ? <XIcon size={21} weight="bold" /> : <ListIcon size={21} weight="bold" />}
          </button>
        </div>
      </nav>
      {signOutError && <p className="workspace-signout-error" role="alert">Could not log out. Please try again.</p>}
      <nav id="mobile-menu" className={`site-header__mobile${open ? " site-header__mobile--open" : ""}`} aria-label="Mobile workspace navigation">
        {[...mobileItems, account].map((item) => <WorkspaceLink key={item.href} item={item} pathname={pathname} onClick={() => setOpen(false)} className="site-header__mobile-item" />)}
      </nav>
    </header>
  );
}

export function Sidebar() {
  const pathname = usePathname();
  const workspace = workspaceFor(pathname);
  const { user } = useAuth();
  const { profile } = useWorkspaceProfile();
  const [collapsed, setCollapsed] = useState(false);
  const items = workspace === "lab" ? lab : breakout;
  return (
    <aside className={`sidebar${collapsed ? " sidebar--collapsed" : ""}`}>
      <div className="sidebar-top">
        <span className="side-label">{workspace === "lab" ? "THE LAB" : "BREAKOUT"}</span>
        <button type="button" className="side-toggle" onClick={() => setCollapsed(!collapsed)}
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"} aria-expanded={!collapsed}><ListIcon size={17} /></button>
      </div>
      <nav aria-label={workspace === "lab" ? "Lab navigation" : "Breakout navigation"}>
        {items.map((item) => <div className="side-group" key={item.href}><WorkspaceLink item={item} pathname={pathname} /></div>)}
      </nav>
      <Link href="/cont" className="side-account" aria-label="My account" aria-current={pathname === "/cont" ? "page" : undefined}>
        <UserCircleIcon size={28} weight="duotone" aria-hidden="true" />
        <span>
          <strong>{profile?.displayName || user?.displayName || user?.email || "My Account"}</strong>
          {profile?.organization && <small title={profile.organization}>{profile.organization}</small>}
        </span>
      </Link>
    </aside>
  );
}
