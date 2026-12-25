import { useEffect, useRef, useState } from "react";

import { useAccessibility } from "@/hooks/use-accessibility";

/** The person has asked the browser to spare the mobile data. */
const savesData = () => Boolean((navigator as Navigator & { connection?: { saveData?: boolean } }).connection?.saveData);

/** The school from above. The picture is there at once, and it stays when the video cannot or should not play. */
const HeroVideo = () => {
  const { reduceMotion } = useAccessibility();
  const video = useRef<HTMLVideoElement>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (reduceMotion) video.current?.pause();
    else void video.current?.play().catch(() => undefined); // a phone that saves its battery refuses, and the picture stays
  }, [reduceMotion]);

  if (failed || savesData()) return <img src="/home-loop.webp" alt="" className="h-full w-full object-cover" />;
  return (
    <video
      ref={video}
      src="/home-loop.mp4"
      poster="/home-loop.webp"
      autoPlay={!reduceMotion}
      loop
      muted
      playsInline
      preload={reduceMotion ? "none" : "auto"}
      aria-hidden="true"
      tabIndex={-1}
      onError={() => setFailed(true)}
      className="h-full w-full object-cover"
    />
  );
};

export default HeroVideo;
