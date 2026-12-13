import Link from "next/link";
import { ArrowLeftIcon, ArrowUpRightIcon, SparkleIcon } from "@phosphor-icons/react/ssr";
import { authHref } from "@/lib/auth-routes";
import styles from "./landing.module.css";

export default function PublicHeader({ account = false }) {
  const wordmark = <><span><SparkleIcon weight="fill" aria-hidden="true" /></span>vybe<i>.</i></>;
  return <header className={account ? `${styles.nav} ${styles.accountNav}` : styles.nav}>
    {account ? <Link href="/" className={styles.wordmark} aria-label="VYBE home">{wordmark}</Link>
      : <div className={styles.wordmark}>{wordmark}</div>}
    {account ? <Link className={styles.entry} href="/">
      <ArrowLeftIcon size={17} weight="bold" aria-hidden="true" /> Back
    </Link> : <a className={styles.entry} href={authHref()} aria-label="Enter platform">
      <span className={styles.flipLabel} aria-hidden="true"><span>Enter platform</span><span>Open VYBE</span></span>
      <ArrowUpRightIcon size={17} weight="bold" aria-hidden="true" />
    </a>}
  </header>;
}
