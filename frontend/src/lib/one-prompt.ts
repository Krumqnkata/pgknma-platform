import { useEffect, useSyncExternalStore } from "react";

/** The small windows at the bottom that ask for something. */
type Ask = "install" | "push";

let cookiesOpen = false;
let asked: Ask | null = null;
const listeners = new Set<() => void>();
const tell = () => listeners.forEach((listener) => listener());
const subscribe = (listener: () => void) => {
  listeners.add(listener);
  return () => { listeners.delete(listener); };
};

let watcher: ResizeObserver | undefined;

/** The `ref` of such a window: the bar of the staff stands over it, not on it. */
export const liftTeamBar = (node: HTMLElement | null) => {
  const lift = (height: number) => document.documentElement.style.setProperty("--prompt-height", `${height}px`);
  watcher?.disconnect();
  if (!node) { lift(0); return; }
  watcher = new ResizeObserver(() => lift(node.offsetHeight + 8));
  watcher.observe(node);
};

export const setCookieWindowOpen = (open: boolean) => {
  if (cookiesOpen === open) return;
  cookiesOpen = open;
  tell();
};

/** One question at a time and one in a visit: never over the cookie window, and not the second after the first. */
export const useAskTurn = (name: Ask, ready: boolean) => {
  const isFree = useSyncExternalStore(subscribe, () => !cookiesOpen && (asked === null || asked === name));
  useEffect(() => {
    if (!ready || !isFree || asked) return;
    asked = name;
    tell();
  }, [isFree, name, ready]);
  return ready && isFree;
};
