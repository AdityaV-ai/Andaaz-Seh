import type { CueType } from "../api/types";
import { Icon, type IconName } from "./Icon";

const CUE: Record<CueType, { icon: IconName; label: string }> = {
  look: { icon: "eye", label: "Look for" },
  smell: { icon: "nose", label: "Smell for" },
  sound: { icon: "ear", label: "Listen for" },
  feel: { icon: "hand", label: "Feel for" },
  taste: { icon: "spoon", label: "Taste" },
};

export function cueLabel(type: CueType): string {
  return CUE[type].label;
}

export function CueIcon({ type, size = 22 }: { type: CueType; size?: number }) {
  return <Icon name={CUE[type].icon} size={size} title={CUE[type].label} />;
}
