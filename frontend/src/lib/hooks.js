// Small shared hooks + app context. No dependencies.
import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { loadWithDeadline } from "./lesson.js";

export const AppContext = createContext({ user: null, logout: () => {} });

/** Setter for the shell's leave guard ({message, onLeave} or null); provided by App. */
export const GuardContext = createContext(() => {});

/**
 * While `message` is set, navigating away through the shell asks first; `onLeave` runs before a confirmed leave.
 * Cleared on unmount.
 */
export function useNavGuard(message, onLeave) {
  const set = useContext(GuardContext);
  const leave = useRef(onLeave);
  leave.current = onLeave;
  useEffect(() => {
    if (!message) return undefined;
    set({ message, onLeave: () => leave.current?.() });
    return () => set(null);
  }, [message, set]);
}

/** Run an async loader on mount / when deps change. Returns {data, error, loading, reload}. */
export function useLoad(fn, deps) {
  const [state, setState] = useState({ data: null, error: null, loading: true });
  const [tick, setTick] = useState(0);
  useEffect(() => {
    let live = true;
    setState((s) => ({ ...s, loading: true, error: null }));
    fn()
      .then((data) => live && setState({ data, error: null, loading: false }))
      .catch((error) => live && setState({ data: null, error, loading: false }));
    return () => {
      live = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick]);
  const reload = useCallback(() => setTick((t) => t + 1), []);
  return { ...state, reload };
}

/** Like useLoad for a slow request: fn(signal); `slow` turns true after a delay; times out (see lib/lesson.js). */
export function useTimedLoad(fn, deps, opts) {
  const [state, setState] = useState({ data: null, error: null, loading: true, slow: false });
  const [tick, setTick] = useState(0);
  useEffect(() => {
    let live = true;
    setState({ data: null, error: null, loading: true, slow: false });
    const { promise, cancel } = loadWithDeadline(fn, { ...opts, onSlow: () => live && setState((s) => ({ ...s, slow: true })) });
    promise
      .then((data) => live && setState({ data, error: null, loading: false, slow: false }))
      .catch((error) => live && setState({ data: null, error, loading: false, slow: false }));
    return () => {
      live = false;
      cancel();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick]);
  const reload = useCallback(() => setTick((t) => t + 1), []);
  return { ...state, reload };
}

/** Callback ref + observed content width (works when the element mounts late). */
export function useWidth() {
  const [width, setWidth] = useState(0);
  const observer = useRef(null);
  const ref = useCallback((el) => {
    observer.current?.disconnect();
    if (el) {
      observer.current = new ResizeObserver(([entry]) => setWidth(Math.floor(entry.contentRect.width)));
      observer.current.observe(el);
    }
  }, []);
  return [ref, width];
}

/** Callback ref + observed content box {w, h}. */
export function useSize() {
  const [size, setSize] = useState({ w: 0, h: 0 });
  const observer = useRef(null);
  const ref = useCallback((el) => {
    observer.current?.disconnect();
    if (el) {
      observer.current = new ResizeObserver(([entry]) =>
        setSize({ w: Math.floor(entry.contentRect.width), h: Math.floor(entry.contentRect.height) })
      );
      observer.current.observe(el);
    }
  }, []);
  return [ref, size];
}

/** Clipboard copy with a short-lived confirmation key. */
export function useCopy() {
  const [copied, setCopied] = useState(null);
  const timer = useRef(null);
  const copy = useCallback(async (text, key = text) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(key);
    } catch {
      setCopied("error");
    }
    clearTimeout(timer.current);
    timer.current = setTimeout(() => setCopied(null), 2000);
  }, []);
  return [copied, copy];
}

export function useDocumentTitle(title) {
  useEffect(() => {
    document.title = title;
  }, [title]);
}

export const prefersReducedMotion = () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;

export function scrollToId(id) {
  document.getElementById(id)?.scrollIntoView({ behavior: prefersReducedMotion() ? "auto" : "smooth", block: "start" });
}
