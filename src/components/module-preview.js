import Link from "next/link";
import { ArrowLeftIcon, SparkleIcon } from "@phosphor-icons/react/ssr";

export default function ModulePreview({ title, children }) {
  return <section className="panel module-preview">
    <SparkleIcon size={34} weight="duotone" /><p className="eyebrow">COMING SOON</p>
    <h1>{title}</h1><p>{children}</p>
    <Link href="/dashboard" className="primary-button"><ArrowLeftIcon size={17} /> Back to overview</Link>
  </section>;
}
