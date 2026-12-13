"use client";

import { useSyncExternalStore } from "react";
import { MoonIcon, SunIcon } from "@phosphor-icons/react";

const storageKey = "vybe:workspace-theme";
const themeEvent = "vybe:theme-change";
let sessionTheme;

function getTheme() {
  try {
    return sessionTheme ?? (window.localStorage.getItem(storageKey) === "light" ? "light" : "dark");
  } catch {
    return sessionTheme ?? "dark";
  }
}

function subscribe(onChange) {
  window.addEventListener("storage", onChange);
  window.addEventListener(themeEvent, onChange);
  return () => {
    window.removeEventListener("storage", onChange);
    window.removeEventListener(themeEvent, onChange);
  };
}

function useTheme() {
  return useSyncExternalStore(subscribe, getTheme, () => "dark");
}

export function WorkspaceTheme({ children }) {
  const theme = useTheme();
  return <div className="workspace-theme" data-theme={theme}>{children}</div>;
}

export function ThemeToggle() {
  const light = useTheme() === "light";
  function toggle() {
    const theme = light ? "dark" : "light";
    try {
      window.localStorage.setItem(storageKey, theme);
      sessionTheme = undefined;
    } catch {
      sessionTheme = theme;
    }
    window.dispatchEvent(new Event(themeEvent));
  }
  const Icon = light ? MoonIcon : SunIcon;
  const label = light ? "Switch to dark mode" : "Switch to light mode";
  return <button type="button" className="icon-btn workspace-theme-toggle" aria-label={label} title={label} onClick={toggle}>
    <Icon size={20} weight="duotone" aria-hidden="true" />
  </button>;
}
