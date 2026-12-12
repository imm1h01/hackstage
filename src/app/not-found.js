import Link from "next/link";

export default function NotFound() {
  return <div className="panel empty"><h1>Page not found</h1><Link className="primary-button" href="/discover">Browse artists</Link></div>;
}
