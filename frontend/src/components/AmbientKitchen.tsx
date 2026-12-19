import { motion, useReducedMotion, useScroll, useSpring, useTransform, type MotionValue } from "motion/react";
import { memo, useEffect, useState } from "react";

import styles from "./AmbientKitchen.module.css";

/**
 * The quiet kitchen behind the pages: line-drawn spices and utensils drifting in the margins,
 * steam rising from the corners and specks of spice dust. Purely decorative (aria-hidden, no
 * pointer events); motion stops for people who prefer reduced motion.
 */

const leaf = (x: number, y: number, r: number) =>
  `<path transform="translate(${x} ${y}) rotate(${r})" d="M0 0c-6-1-10-5-10-11 6 0 10 5 10 11z"/>`;

const SKETCHES: Record<string, string> = {
  chilli: `<path d="M12 48c11-2 23-11 31-25 2-4 6-6 9-4 2 2 1 5-1 8-8 14-22 24-36 25-3 0-4-3-3-4z"/><path d="M50 19c1-5 4-8 9-9M47 17c-2-3-1-6 1-8"/><path d="M22 44c8-3 16-9 22-18" opacity=".55"/>`,
  curryLeaf: `<path d="M8 58C22 44 38 28 56 8"/>${[0, 1, 2, 3, 4].map((i) => leaf(14 + i * 9, 50 - i * 9, -40) + leaf(16 + i * 9, 52 - i * 9, 130)).join("")}`,
  cardamom: `<path d="M32 6c10 8 13 21 11 33-2 10-6 17-11 19-5-2-9-9-11-19-2-12 1-25 11-33z"/><path d="M32 10v44M25 19c4 7 4 21 0 31M39 19c-4 7-4 21 0 31" opacity=".6"/>`,
  starAnise: `${[0, 45, 90, 135, 180, 225, 270, 315].map((a) => `<path transform="rotate(${a} 32 32)" d="M32 32 27 13c2-6 8-6 10 0z"/>`).join("")}<circle cx="32" cy="32" r="3"/>`,
  cinnamon: `<path d="M10 44 44 14c3-3 8-2 10 1s1 7-2 9L18 54c-3 2-7 1-9-2s-2-6 1-8z"/><path d="M44 14c-2 3-1 7 2 9s7 1 8-2M14 48c3-2 8-6 12-10" opacity=".6"/>`,
  garlic: `<path d="M32 10c4 6 15 10 17 22 2 14-6 22-17 22S13 46 15 32c2-12 13-16 17-22z"/><path d="M32 10V5M32 24c-6 6-8 16-6 28M32 24c6 6 8 16 6 28" opacity=".6"/>`,
  kadhai: `<path d="M8 30h48c0 14-10 22-24 22S8 44 8 30z"/><path d="M8 30c-4-1-6-4-3-7M56 30c4-1 6-4 3-7"/><path d="M22 22c0-4 4-4 4-8M32 21c0-4 4-4 4-8M42 22c0-4 4-4 4-8" opacity=".55"/>`,
  teaCup: `<path d="M14 26h30v11c0 9-7 15-15 15s-15-6-15-15z"/><path d="M44 30c6 0 8 3 8 6s-3 6-8 6M10 56h40"/><path d="M24 18c0-4 4-4 4-8M33 18c0-4 4-4 4-8" opacity=".55"/>`,
  tomato: `<path d="M32 18c12 0 22 8 22 20S44 56 32 56 10 50 10 38s10-20 22-20z"/><path d="M32 18l-7-6M32 18l7-6M32 18v-9M32 18l-10 2M32 18l10 2" opacity=".7"/>`,
  onion: `<path d="M32 9c2 6 17 12 17 27 0 11-8 18-17 18S15 47 15 36c0-15 15-21 17-27z"/><path d="M32 54v4M26 55l-2 5M38 55l2 5M32 18c-6 6-9 14-9 22M32 18c6 6 9 14 9 22" opacity=".6"/>`,
  ladle: `<path d="M48 6 26 38"/><path d="M14 40a10 10 0 1 0 15 8"/><path d="M14 40c4-3 10-4 15 0" opacity=".6"/>`,
  coriander: `<path d="M32 58V30"/><path d="M32 30c-11 0-19-6-19-14 6-2 12 0 15 4 0-6 2-10 4-12 2 2 4 6 4 12 3-4 9-6 15-4 0 8-8 14-19 14z"/>`,
  seeds: `<circle cx="20" cy="24" r="2.4"/><circle cx="30" cy="18" r="2.4"/><circle cx="38" cy="28" r="2.4"/><circle cx="26" cy="34" r="2.4"/><circle cx="44" cy="40" r="2.4"/><circle cx="34" cy="44" r="2.4"/>`,
};

interface Item {
  kind: keyof typeof SKETCHES;
  x: number; // % of viewport width
  y: number; // % of viewport height
  size: number;
  rotate: number;
  depth: number; // parallax strength
  duration: number;
  delay: number;
  side: "edge" | "mid";
}

// Mostly in the side margins, where the pages don't reach; a few faint ones behind the content.
const ITEMS: Item[] = [
  { kind: "curryLeaf", x: 3, y: 12, size: 120, rotate: -12, depth: 0.12, duration: 19, delay: 0, side: "edge" },
  { kind: "chilli", x: 8, y: 46, size: 86, rotate: 18, depth: 0.2, duration: 15, delay: 2, side: "edge" },
  { kind: "starAnise", x: 2, y: 74, size: 70, rotate: 0, depth: 0.08, duration: 23, delay: 1, side: "edge" },
  { kind: "kadhai", x: 5, y: 90, size: 104, rotate: -6, depth: 0.16, duration: 21, delay: 3, side: "edge" },
  { kind: "cardamom", x: 12, y: 28, size: 52, rotate: 30, depth: 0.25, duration: 13, delay: 4, side: "edge" },
  { kind: "teaCup", x: 90, y: 14, size: 92, rotate: 6, depth: 0.14, duration: 20, delay: 1, side: "edge" },
  { kind: "cinnamon", x: 94, y: 38, size: 96, rotate: -20, depth: 0.22, duration: 17, delay: 0, side: "edge" },
  { kind: "garlic", x: 86, y: 58, size: 66, rotate: 10, depth: 0.1, duration: 22, delay: 2, side: "edge" },
  { kind: "coriander", x: 95, y: 74, size: 84, rotate: 14, depth: 0.18, duration: 16, delay: 5, side: "edge" },
  { kind: "tomato", x: 88, y: 92, size: 74, rotate: -8, depth: 0.12, duration: 24, delay: 3, side: "edge" },
  { kind: "seeds", x: 14, y: 64, size: 48, rotate: 0, depth: 0.3, duration: 14, delay: 6, side: "edge" },
  { kind: "onion", x: 83, y: 26, size: 56, rotate: -14, depth: 0.28, duration: 18, delay: 4, side: "edge" },
  { kind: "ladle", x: 30, y: 84, size: 90, rotate: 24, depth: 0.06, duration: 26, delay: 2, side: "mid" },
  { kind: "starAnise", x: 64, y: 8, size: 54, rotate: 20, depth: 0.05, duration: 25, delay: 7, side: "mid" },
  { kind: "chilli", x: 70, y: 70, size: 70, rotate: -30, depth: 0.07, duration: 22, delay: 1, side: "mid" },
];

const DUST = Array.from({ length: 22 }, (_, i) => ({
  left: (i * 37) % 100,
  size: 2 + ((i * 7) % 4),
  duration: 18 + ((i * 11) % 16),
  delay: -((i * 13) % 30),
  tone: i % 3,
}));

export const AmbientKitchen = memo(function AmbientKitchen({ dim = false }: { dim?: boolean }) {
  const reduce = useReducedMotion();
  const { scrollY } = useScroll();
  const pointer = usePointerOffset(!reduce);

  return (
    <div className={`${styles.layer} ${dim ? styles.dim : ""} no-print`} aria-hidden>
      {ITEMS.map((item, i) => (
        <Sketch key={i} item={item} scrollY={scrollY} pointer={pointer} still={!!reduce} />
      ))}
      <Steam className={styles.steamLeft ?? ""} still={!!reduce} />
      <Steam className={styles.steamRight ?? ""} still={!!reduce} delay={2.5} />
      {!reduce
        ? DUST.map((d, i) => (
            <span
              key={i}
              className={`${styles.dust} ${styles[`tone${d.tone}`]}`}
              style={{ left: `${d.left}%`, width: d.size, height: d.size, animationDuration: `${d.duration}s`, animationDelay: `${d.delay}s` }}
            />
          ))
        : null}
    </div>
  );
});

function Sketch({ item, scrollY, pointer, still }: {
  item: Item; scrollY: MotionValue<number>; pointer: { x: MotionValue<number>; y: MotionValue<number> }; still: boolean;
}) {
  const parallaxY = useTransform(scrollY, (v) => -v * item.depth);
  const px = useTransform(pointer.x, (v) => v * item.depth * 60);
  const py = useTransform(pointer.y, (v) => v * item.depth * 60);
  return (
    <motion.div
      className={`${styles.sketch} ${item.side === "mid" ? styles.mid : ""}`}
      style={{
        left: `${item.x}%`, top: `${item.y}%`, width: item.size, height: item.size,
        marginLeft: -item.size / 2, marginTop: -item.size / 2, x: px, y: parallaxY,
      }}
    >
      <motion.svg
        viewBox="0 0 64 64"
        width="100%"
        height="100%"
        fill="none"
        stroke="currentColor"
        strokeWidth={1.4}
        strokeLinecap="round"
        strokeLinejoin="round"
        style={{ y: py, rotate: item.rotate }}
        initial={{ opacity: 0 }}
        animate={
          still
            ? { opacity: 1 }
            : { opacity: 1, rotate: [item.rotate, item.rotate + 7, item.rotate - 4, item.rotate], translateY: [0, -16, 6, 0] }
        }
        transition={
          still
            ? { duration: 0 }
            : {
                opacity: { duration: 1.6, delay: item.delay * 0.15 },
                rotate: { duration: item.duration, repeat: Infinity, ease: "easeInOut", delay: item.delay },
                translateY: { duration: item.duration * 0.8, repeat: Infinity, ease: "easeInOut", delay: item.delay },
              }
        }
        dangerouslySetInnerHTML={{ __html: SKETCHES[item.kind] ?? "" }}
      />
    </motion.div>
  );
}

function Steam({ className, still, delay = 0 }: { className: string; still: boolean; delay?: number }) {
  const paths = ["M20 120c-10-14 10-22 0-36s10-22 0-36", "M34 120c-10-14 10-22 0-36s10-22 0-36s10-20 2-30", "M48 120c-10-14 10-22 0-36s10-22 0-36"];
  return (
    <svg className={className} viewBox="0 0 70 130" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round">
      {paths.map((d, i) => (
        <motion.path
          key={i}
          d={d}
          initial={{ pathLength: 0, opacity: 0 }}
          animate={still ? { pathLength: 1, opacity: 0.5 } : { pathLength: [0, 1, 1], opacity: [0, 0.7, 0], y: [8, -10, -24] }}
          transition={still ? { duration: 0 } : { duration: 6, repeat: Infinity, delay: delay + i * 1.1, ease: "easeOut" }}
        />
      ))}
    </svg>
  );
}

/** Pointer position relative to the viewport centre, -0.5..0.5, smoothed. */
function usePointerOffset(enabled: boolean) {
  const x = useSpring(0, { stiffness: 40, damping: 20 });
  const y = useSpring(0, { stiffness: 40, damping: 20 });
  const [fine] = useState(() => typeof window !== "undefined" && window.matchMedia("(pointer: fine)").matches);
  useEffect(() => {
    if (!enabled || !fine) return;
    const onMove = (e: PointerEvent) => {
      x.set(e.clientX / window.innerWidth - 0.5);
      y.set(e.clientY / window.innerHeight - 0.5);
    };
    window.addEventListener("pointermove", onMove, { passive: true });
    return () => window.removeEventListener("pointermove", onMove);
  }, [enabled, fine, x, y]);
  return { x, y };
}
