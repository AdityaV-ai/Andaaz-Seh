/** Shared motion presets. Every animated component pulls timings from here. */
import type { Transition, Variants } from "motion/react";

export const easeInk = [0.22, 0.8, 0.24, 1] as const;

export const pageEnter: Variants = {
  hidden: { opacity: 0, y: 14 },
  show: { opacity: 1, y: 0, transition: { duration: 0.45, ease: easeInk } },
  exit: { opacity: 0, y: -8, transition: { duration: 0.2 } },
};

/** A line of handwriting appearing left to right, as if being written. */
export const inkLine: Variants = {
  hidden: { clipPath: "inset(0 100% 0 0)", opacity: 0.2 },
  show: (i: number = 0) => ({
    clipPath: "inset(0 0% 0 0)",
    opacity: 1,
    transition: { duration: 0.55, ease: easeInk, delay: i * 0.07 },
  }),
};

export const stampIn: Transition = { type: "spring", stiffness: 520, damping: 18, mass: 0.7 };

export const popover: Variants = {
  hidden: { opacity: 0, y: 6, scale: 0.97 },
  show: { opacity: 1, y: 0, scale: 1, transition: { duration: 0.18, ease: easeInk } },
  exit: { opacity: 0, y: 4, scale: 0.98, transition: { duration: 0.12 } },
};
