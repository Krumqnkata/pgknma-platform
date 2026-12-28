import type { SiteArtName } from "@/components/art/SiteArt";
import type { ThemePreference } from "@/lib/themes";

export type ThemeOption = {
  value: ThemePreference;
  label: string;
  description: string;
  art: SiteArtName;
  colors: readonly [string, string, string];
};

export const THEME_OPTIONS: readonly ThemeOption[] = [
  {
    value: "system",
    label: "Автоматична",
    description: "Следва устройството",
    art: "laptop",
    colors: ["#f8fafc", "#64748b", "#0f172a"],
  },
  {
    value: "light",
    label: "Светла",
    description: "Чиста и светла",
    art: "sun",
    colors: ["#f1f8f8", "#14b8a6", "#123838"],
  },
  {
    value: "dark",
    label: "Тъмна",
    description: "Класическа тъмна",
    art: "moon",
    colors: ["#0d2626", "#2dd4bf", "#ecfdfb"],
  },
  {
    value: "school",
    label: "Училищна",
    description: "Тюркоаз и златисто",
    art: "cap",
    colors: ["#fbf8ef", "#0f8f83", "#e6ad24"],
  },
  {
    value: "ocean",
    label: "Океан",
    description: "Дълбоко синьо и циан",
    art: "wave",
    colors: ["#0d1b31", "#22d3ee", "#dff8ff"],
  },
  {
    value: "forest",
    label: "Горска",
    description: "Спокойни зелени тонове",
    art: "tree",
    colors: ["#f2f7ed", "#2f855a", "#183a2a"],
  },
  {
    value: "midnight",
    label: "Полунощ",
    description: "Мастилено и виолетово",
    art: "star",
    colors: ["#101020", "#9b87f5", "#f1efff"],
  },
] as const;
