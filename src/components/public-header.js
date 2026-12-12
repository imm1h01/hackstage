import Link from "next/link";
import { ArrowLeftIcon, ArrowUpRightIcon, SparkleIcon } from "@phosphor-icons/react/ssr";
import { authHref } from "@/lib/auth-routes";
import styles from "./landing.module.css";

export default function PublicHeader({ account = false }) {
  const wordmark = <><span><SparkleIcon weight="fill" aria-hidden="true" /></span>vybe<i>.</i></>;
  return <header className={account ? `${styles.nav} ${styles.accountNav}` : styles.nav}>
    {account ? <Link href="/" className={styles.wordmark} aria-label="VYBE, pagina principală">{wordmark}</Link>
      : <div className={styles.wordmark}>{wordmark}</div>}
    {!account && <nav className={styles.navLinks} aria-label="Navigare prezentare">
      <a href="#module">Module</a>
      <a href="#flux">Cum funcționează</a>
    </nav>}
    {account ? <Link className={styles.entry} href="/">
      <ArrowLeftIcon size={17} weight="bold" aria-hidden="true" /> Înapoi la prezentare
    </Link> : <a className={styles.entry} href={authHref()} aria-label="Intră în platformă">
      <span className={styles.flipLabel} aria-hidden="true"><span>Intră în platformă</span><span>Deschide VYBE</span></span>
      <ArrowUpRightIcon size={17} weight="bold" aria-hidden="true" />
    </a>}
  </header>;
}
