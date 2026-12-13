import "server-only";
import katex from "katex";
import styles from "./math-equation.module.css";

export default function MathEquation({ latex }) {
  const markup = katex.renderToString(latex, { displayMode: true, output: "mathml", trust: false });
  return <div className={styles.equation} dangerouslySetInnerHTML={{ __html: markup }} />;
}
