import { useEffect, useSyncExternalStore } from "react";

/** The small windows at the bottom that ask for something. */
type Ask = "install" | "push";
/** „later“: it may ask, but not yet, for example only on the second page. */
type Wish = "no" | "later" | "now";

const TURN_KEY = "pgknma-ask-turn-v1";
const QUIET = 30 * 24 * 60 * 60 * 1000;

let cookiesOpen = false;
let asked: Ask | null = null;
let turn: Ask | null = null;
const wishes: Record<Ask, Wish> = { install: "no", push: "later" };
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

/** A closed window does not come back for a month. */
export const closeForNow = (key: string) => localStorage.setItem(key, String(Date.now()));
export const isClosedForNow = (key: string) => {
  const since = Date.now() - Number(localStorage.getItem(key) || 0);
  return since >= 0 && since < QUIET;
};

/**
 * One question at a time and one in a visit, never over the cookie window. The visits belong to the two windows in
 * turn, the first one to the notifications; the other may ask only when that one has nothing to ask. Without this
 * the window about installing, which is ready at once, was always first and the notifications never had their turn.
 */
export const useAskTurn = (name: Ask, wish: Wish) => {
  const isFree = useSyncExternalStore(subscribe, () => !cookiesOpen && (asked ? asked === name : turn !== null && (turn === name || wishes[turn] === "no")));

  useEffect(() => {
    if (!turn) {
      turn = localStorage.getItem(TURN_KEY) === "push" ? "install" : "push";
      localStorage.setItem(TURN_KEY, turn);
    }
    wishes[name] = wish;
    tell();
  }, [name, wish]);

  useEffect(() => {
    if (wish !== "now" || !isFree || asked) return;
    asked = name;
    tell();
  }, [isFree, name, wish]);

  return wish === "now" && isFree;
};
