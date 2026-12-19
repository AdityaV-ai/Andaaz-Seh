import type { HTMLAttributes, ReactNode } from "react";

import styles from "./Paper.module.css";

interface PaperProps extends HTMLAttributes<HTMLDivElement> {
  children: ReactNode;
  ruled?: boolean;
  margin?: boolean;
  stain?: "a" | "b";
  as?: "div" | "section" | "article" | "aside";
}

/** A sheet of aged paper: the base surface for everything written. */
export function Paper({ children, ruled, margin, stain, as: Tag = "div", className = "", ...rest }: PaperProps) {
  const classes = [styles.paper, ruled && styles.ruled, margin && styles.margin, className].filter(Boolean).join(" ");
  return (
    <Tag className={classes} data-stain={stain} {...rest}>
      {children}
    </Tag>
  );
}
