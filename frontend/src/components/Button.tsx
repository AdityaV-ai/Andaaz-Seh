import type { ButtonHTMLAttributes, ReactNode } from "react";
import { Link } from "react-router";

import styles from "./Button.module.css";
import { Icon, type IconName } from "./Icon";

type Variant = "primary" | "accent" | "secondary" | "ghost" | "onTable" | "onTableGhost";
type Size = "small" | "medium" | "large";

interface CommonProps {
  variant?: Variant;
  size?: Size;
  icon?: IconName;
  iconRight?: IconName;
  block?: boolean;
  children?: ReactNode;
}

function classes(variant: Variant, size: Size, block?: boolean, extra?: string) {
  return [styles.button, styles[variant], size !== "medium" && styles[size], block && styles.block, extra]
    .filter(Boolean)
    .join(" ");
}

interface ButtonProps extends CommonProps, ButtonHTMLAttributes<HTMLButtonElement> {
  busy?: boolean;
}

export function Button({ variant = "primary", size = "medium", icon, iconRight, block, busy, children, className, disabled, ...rest }: ButtonProps) {
  return (
    <button type="button" className={classes(variant, size, block, className)} disabled={disabled || busy} aria-busy={busy || undefined} {...rest}>
      {busy ? <span className={styles.spinner} aria-hidden /> : icon ? <Icon name={icon} size={18} /> : null}
      {children}
      {iconRight && !busy ? <Icon name={iconRight} size={18} /> : null}
    </button>
  );
}

interface LinkButtonProps extends CommonProps {
  to: string;
  className?: string;
  "aria-label"?: string;
}

export function LinkButton({ to, variant = "primary", size = "medium", icon, iconRight, block, children, className, ...rest }: LinkButtonProps) {
  return (
    <Link to={to} className={classes(variant, size, block, className)} {...rest}>
      {icon ? <Icon name={icon} size={18} /> : null}
      {children}
      {iconRight ? <Icon name={iconRight} size={18} /> : null}
    </Link>
  );
}
