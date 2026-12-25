import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { useLocation, useNavigationType } from "react-router-dom";

const places = new Map<string, number>();

/**
 * A new page starts from its top and says its name to a screen reader; „Назад“ returns to the same place.
 * Without this the keyboard would stay on a link that is no longer on the page.
 */
const ScrollToTop = () => {
  const { pathname, key } = useLocation();
  const navigation = useNavigationType();
  const shown = useRef(pathname);
  const [name, setName] = useState("");

  useEffect(() => {
    window.history.scrollRestoration = "manual";
  }, []);

  useEffect(() => {
    const remember = () => places.set(key, window.scrollY);
    window.addEventListener("scroll", remember, { passive: true });
    return () => window.removeEventListener("scroll", remember);
  }, [key]);

  useLayoutEffect(() => {
    if (shown.current === pathname) return undefined;
    shown.current = pathname;
    document.getElementById("main-content")?.focus({ preventScroll: true });
    const announce = window.setTimeout(() => setName(document.title), 700);

    const place = navigation === "POP" ? places.get(key) ?? 0 : 0;
    window.scrollTo(0, place);
    // The page may still be loading and be too short for the old place.
    let tries = 0;
    const settle = window.setInterval(() => {
      tries += 1;
      if (place && Math.abs(window.scrollY - place) > 2) window.scrollTo(0, place);
      if (!place || tries > 12 || Math.abs(window.scrollY - place) <= 2) window.clearInterval(settle);
    }, 80);
    const stop = () => window.clearInterval(settle);
    window.addEventListener("wheel", stop, { once: true, passive: true });
    window.addEventListener("touchstart", stop, { once: true, passive: true });
    return () => {
      window.clearTimeout(announce);
      stop();
      window.removeEventListener("wheel", stop);
      window.removeEventListener("touchstart", stop);
    };
  }, [key, navigation, pathname]);

  return <p role="status" className="sr-only">{name}</p>;
};

export default ScrollToTop;
