import { Suspense } from "react";
import { AuthProvider } from "@/components/auth-provider";
import { ArtistSelectionProvider } from "@/components/artist-selection";
import WorkspaceProfileProvider from "@/components/profile-provider";
import { SiteHeader, Sidebar } from "@/components/site-header";
import { WorkspaceTheme } from "@/components/workspace-theme";
import { requirePlatformSession } from "@/lib/require-session";
import Loading from "./loading";

async function VerifiedWorkspace({ children }) {
  const { uid } = await requirePlatformSession();
  return (
    <AuthProvider protectedWorkspace>
      <WorkspaceProfileProvider key={uid} uid={uid}>
        <ArtistSelectionProvider><div className="site-frame">
          <a className="workspace-skip" href="#content">Skip to content</a>
          <Suspense fallback={<div className="header-fallback" aria-hidden="true" />}><SiteHeader /></Suspense>
          <div className="workspace">
            <Suspense><Sidebar /></Suspense>
            <main id="content" tabIndex={-1} className="workspace-main">{children}</main>
          </div>
        </div></ArtistSelectionProvider>
      </WorkspaceProfileProvider>
    </AuthProvider>
  );
}

export default function PlatformLayout({ children }) {
  return <WorkspaceTheme>
    <Suspense fallback={<div className="site-frame"><Loading /></div>}><VerifiedWorkspace>{children}</VerifiedWorkspace></Suspense>
  </WorkspaceTheme>;
}
