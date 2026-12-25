import { useCallback, useState } from "react";

import { useSiteContent } from "@/hooks/use-site-content";
import type { JokeKind } from "@/lib/site-content";

/**
 * One of the jokes from „Шеги и закачки“ in the admin. They only sit next to the real information, such as
 * the reason for an error. Chosen once, so it does not change with every refresh; `another` asks for the next.
 */
export const useJoke = (kind: JokeKind) => {
  const jokes = useSiteContent().jokes[kind];
  const [place, setPlace] = useState(() => ({ start: Math.random(), step: 0 }));
  const another = useCallback(() => setPlace((now) => ({ ...now, step: now.step + 1 })), []);
  return { joke: jokes[(Math.floor(place.start * jokes.length) + place.step) % jokes.length] ?? "", another };
};
