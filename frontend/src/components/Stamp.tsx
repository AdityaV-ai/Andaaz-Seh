import { motion, useReducedMotion } from "motion/react";

import { stampIn } from "../design/motion";
import styles from "./Stamp.module.css";

interface StampProps {
  children: string;
  tone?: "red" | "green";
  /** Animate in (a stamp being pressed). */
  pressed?: boolean;
  rotate?: number;
  className?: string;
}

/** A rubber-stamp mark, e.g. "PAKKA" on a confirmed amount. */
export function Stamp({ children, tone = "red", pressed = false, rotate = -8, className = "" }: StampProps) {
  const reduce = useReducedMotion();
  return (
    <motion.span
      className={`${styles.stamp} ${styles[tone]} ${className}`}
      initial={pressed && !reduce ? { scale: 1.9, opacity: 0, rotate: rotate - 10 } : false}
      animate={{ scale: 1, opacity: 1, rotate }}
      transition={stampIn}
    >
      {children}
    </motion.span>
  );
}
