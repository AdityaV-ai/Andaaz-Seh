import { motion, useReducedMotion } from "motion/react";

/** A quill pen writing a wavy line; used while the recipe is being written. */
export function QuillWriting({ size = 120 }: { size?: number }) {
  const reduce = useReducedMotion();
  return (
    <svg width={size} height={size * 0.62} viewBox="0 0 200 124" aria-hidden>
      <motion.path
        d="M14 104c14-10 22 8 36-2s20 8 34-2 22 8 36-2 20 8 34-2 18 6 30-2"
        fill="none"
        stroke="var(--ink-700)"
        strokeWidth="3"
        strokeLinecap="round"
        initial={{ pathLength: 0 }}
        animate={reduce ? { pathLength: 1 } : { pathLength: [0, 1, 1] }}
        transition={reduce ? { duration: 0 } : { duration: 2.6, times: [0, 0.8, 1], repeat: Infinity, ease: "easeInOut" }}
      />
      <motion.g
        animate={reduce ? undefined : { x: [0, 160, 160, 0], y: [0, -2, -2, 0], rotate: [0, 4, 4, 0] }}
        transition={{ duration: 2.6, times: [0, 0.8, 0.9, 1], repeat: Infinity, ease: "easeInOut" }}
      >
        <path d="M18 100 46 22c6-14 24-20 34-16-2 10-10 26-26 38L22 104z" fill="var(--paper-50)" stroke="var(--ink-900)" strokeWidth="2.4" strokeLinejoin="round" />
        <path d="M24 98 60 34M36 58c6 2 10 0 14-4M30 74c6 2 10 0 14-4" stroke="var(--ink-500)" strokeWidth="1.6" strokeLinecap="round" fill="none" />
        <path d="M18 100l-3 8 7-4z" fill="var(--ink-900)" />
      </motion.g>
    </svg>
  );
}
