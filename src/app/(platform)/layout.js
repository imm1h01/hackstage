import { Suspense } from "react";
import { AuthProvider } from "@/components/auth-provider";
import WorkspaceProfileProvider from "@/components/profile-provider";
import { SiteHeader, Sidebar } from "@/components/site-header";
import { demoMode } from "@/lib/intelligence";
import { requirePlatformSession } from "@/lib/require-session";
import Loading from "./loading";

async function VerifiedWorkspace({ children }) {
  const { uid } = await requirePlatformSession();
  return (
    <AuthProvider protectedWorkspace>
      <WorkspaceProfileProvider key={uid} uid={uid}>
        <div className="site-frame">
          <Suspense fallback={<div className="header-fallback" aria-hidden="true" />}><SiteHeader /></Suspense>
          <div className="workspace">
            <Suspense><Sidebar demo={demoMode} /></Suspense>
            <main id="content" className="workspace-main">{children}</main>
          </div>
        </div>
      </WorkspaceProfileProvider>
    </AuthProvider>
  );
}

export default function PlatformLayout({ children }) {
  return <Suspense fallback={<div className="site-frame"><Loading /></div>}><VerifiedWorkspace>{children}</VerifiedWorkspace></Suspense>;
}
