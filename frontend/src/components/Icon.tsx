import type { SVGProps } from "react";

/** Hand-drawn style line icons (one stroke weight, round caps) so they read as ink sketches. */
const PATHS: Record<string, string> = {
  mic: "M12 3.5c1.8 0 3 1.3 3 3.1v5.2c0 1.8-1.2 3.2-3 3.2s-3-1.4-3-3.2V6.6c0-1.8 1.2-3.1 3-3.1zM6 11.6c.2 3.6 2.6 6 6 6s5.9-2.4 6-6M12 17.8v3M9 20.8h6",
  upload: "M12 15.5V4.2M7.6 8.3 12 4l4.4 4.3M5 14.6v3.5c0 1.1.8 1.9 1.9 1.9h10.2c1.1 0 1.9-.8 1.9-1.9v-3.5",
  pen: "M4.5 19.5l1-4.2L15.8 5a2 2 0 0 1 2.9 0l.4.4a2 2 0 0 1 0 2.9L8.8 18.6l-4.3.9zM13.7 7.2l3.2 3.1",
  book: "M4 5.5c2.6-1 5.6-1 8 .8 2.4-1.8 5.4-1.8 8-.8v13c-2.6-1-5.6-1-8 .8-2.4-1.8-5.4-1.8-8-.8zM12 6.3v13",
  eye: "M2.8 12.2C5 8 8.2 6 12 6s7 2 9.2 6.2C19 16.3 15.8 18.4 12 18.4s-7-2.1-9.2-6.2zM12 14.9a2.7 2.7 0 1 0 0-5.4 2.7 2.7 0 0 0 0 5.4z",
  nose: "M11 4c-.6 3.2-1.8 6-3.6 8.6-1 1.5-.6 3.4 1 4.1 1.2.5 2.2.1 3-.6.8.7 1.9 1.1 3 .6M14.4 4.4c.5 2.8 1.6 5.4 3.2 7.6M5.5 19.6c1.5-.8 3-1 4.5-.5",
  ear: "M8.2 9.2C8.2 6 10.3 4 13 4s4.8 2 4.8 5.1c0 2.3-1.4 3.4-2.5 4.4-1 .9-1.4 1.8-1.4 3.1 0 1.9-1.4 3.4-3.3 3.4-1.4 0-2.4-.7-3-1.8M11 9.6c0-1.3.9-2.1 2-2.1s2 .8 2 2",
  hand: "M8.5 11.5V5.6c0-.9.6-1.5 1.4-1.5s1.4.6 1.4 1.5v5.2M11.3 10.4V4.4c0-.9.6-1.5 1.4-1.5s1.4.6 1.4 1.5v6M14.1 10.6V5.7c0-.9.6-1.5 1.4-1.5s1.4.6 1.4 1.5v7.5c0 4-2.4 7-6 7-2.5 0-4-1.2-5.3-3.4L4 13.7c-.5-.8-.2-1.7.6-2 .7-.3 1.4 0 1.9.6l2 2.3",
  spoon: "M14.8 3.8c2 0 3.7 2 3.7 4.4 0 2.2-1.4 3.9-3.2 4.3L9 20.3c-.6.6-1.5.6-2 0-.6-.5-.6-1.4 0-2l7.6-6.2c-.6-.8-.9-1.9-.9-3 0-2.5 0-5.3 1.1-5.3z",
  clock: "M12 20.5a8.5 8.5 0 1 0 0-17 8.5 8.5 0 0 0 0 17zM12 7.5V12l3 2",
  share: "M8.6 10.6l6.8-3.8M8.6 13.4l6.8 3.8M6 14.6a2.6 2.6 0 1 0 0-5.2 2.6 2.6 0 0 0 0 5.2zM18 8.8a2.6 2.6 0 1 0 0-5.2 2.6 2.6 0 0 0 0 5.2zM18 20.4a2.6 2.6 0 1 0 0-5.2 2.6 2.6 0 0 0 0 5.2z",
  pot: "M4 10h16v5.5c0 2.5-2 4.5-4.5 4.5h-7C6 20 4 18 4 15.5zM2.5 10h19M9 6.8c0-1.2 1-1.4 1-2.6M13.4 7c0-1.2 1-1.4 1-2.6",
  check: "M4.5 12.8l4.6 4.4L19.5 6.8",
  arrowRight: "M5 12h13.5M13.6 6.8 18.8 12l-5.2 5.2",
  arrowLeft: "M19 12H5.5M10.4 6.8 5.2 12l5.2 5.2",
  retry: "M19.4 12.2a7.4 7.4 0 1 1-2.3-5.4M19.6 4.2v4.6H15",
  quote: "M5.5 17.8c2.2-1 3.4-2.8 3.4-5.6V7H4.8v5.2h4M15 17.8c2.2-1 3.4-2.8 3.4-5.6V7h-4.1v5.2h4",
  close: "M6 6l12 12M18 6 6 18",
  stop: "M7.5 6.5h9c.6 0 1 .4 1 1v9c0 .6-.4 1-1 1h-9c-.6 0-1-.4-1-1v-9c0-.6.4-1 1-1z",
  printer: "M7 8.5V4h10v4.5M7 17H5a1.5 1.5 0 0 1-1.5-1.5v-5.5C3.5 9.2 4.2 8.5 5 8.5h14c.8 0 1.5.7 1.5 1.5v5.5A1.5 1.5 0 0 1 19 17h-2M7 14h10v6H7z",
  list: "M9 6.5h11M9 12h11M9 17.5h11M4.5 6.5h.1M4.5 12h.1M4.5 17.5h.1",
  alert: "M12 4.2 21 19.5H3zM12 10v4.2M12 17h.1",
  trash: "M4.5 7h15M9.5 7V4.8h5V7M6.5 7l.9 12.3c.1.9.8 1.7 1.8 1.7h5.6c1 0 1.7-.8 1.8-1.7L17.5 7",
};

export type IconName = keyof typeof PATHS;

interface IconProps extends SVGProps<SVGSVGElement> {
  name: IconName;
  size?: number;
  title?: string;
}

export function Icon({ name, size = 20, title, strokeWidth = 1.7, ...rest }: IconProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={strokeWidth}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden={title ? undefined : true}
      role={title ? "img" : undefined}
      {...rest}
    >
      {title ? <title>{title}</title> : null}
      <path d={PATHS[name]} />
    </svg>
  );
}
