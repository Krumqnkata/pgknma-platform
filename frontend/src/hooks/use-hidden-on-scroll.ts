import { useEffect, useState } from "react";

/** True while somebody reads downwards; a small move up or the top of the page brings the thing back. */
export const useHiddenOnScroll = () => {
  const [hidden, setHidden] = useState(false);

  useEffect(() => {
    let last = window.scrollY;
    const follow = () => {
      const now = window.scrollY;
      if (Math.abs(now - last) < 12) return;
      setHidden(now > last && now > 160);
      last = now;
    };
    window.addEventListener("scroll", follow, { passive: true });
    return () => window.removeEventListener("scroll", follow);
  }, []);

  return hidden;
};
