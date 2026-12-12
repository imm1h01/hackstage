"use client";

import { useRouter } from "next/navigation";

export default function ErrorPage({ reset }) {
  const router = useRouter();
  function retry() {
    router.refresh();
    reset();
  }
  return <div className="panel empty"><h1>Intelligence is unavailable</h1><p>The data service could not be reached. Try again in a moment.</p><button className="primary-button" type="button" onClick={retry}>Try again</button></div>;
}
