import { useEffect, useState } from "react";
import { Wifi, X } from "lucide-react";

import { SiteArt } from "@/components/art/SiteArt";

export const OfflineStatusToast = () => {
  const [status, setStatus] = useState<"online" | "offline" | null>(navigator.onLine ? null : "offline");

  useEffect(() => {
    let timer = 0;
    const online = () => {
      setStatus("online");
      timer = window.setTimeout(() => setStatus(null), 2000);
    };
    const offline = () => {
      window.clearTimeout(timer); // the connection fell again before „възстановена“ was gone
      setStatus("offline");
    };
    window.addEventListener("online", online);
    window.addEventListener("offline", offline);
    return () => {
      window.clearTimeout(timer);
      window.removeEventListener("online", online);
      window.removeEventListener("offline", offline);
    };
  }, []);

  return (
    <div role="status" className="pointer-events-none fixed left-1/2 top-4 z-[200] w-[calc(100%-2rem)] max-w-sm -translate-x-1/2">
      {status === "offline" && (
        <div className="pointer-events-auto flex items-center gap-3 rounded-2xl border border-red-500/20 bg-red-950/95 p-4 text-red-100 shadow-2xl backdrop-blur-xl motion-safe:animate-in motion-safe:fade-in motion-safe:slide-in-from-top-4">
          <SiteArt name="plug" className="art-wiggle h-12 w-12 shrink-0" />
          <div className="min-w-0 flex-1">
            <p className="text-sm font-bold text-white">Някой извади щепсела</p>
            <p className="mt-0.5 text-xs font-medium leading-snug">
              Няма интернет. Вече отворените страници се виждат, но гласуването, коментарите и формите чакат връзката.
            </p>
          </div>
          <button type="button" onClick={() => setStatus(null)} aria-label="Затворете" className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-white/5 transition-colors hover:bg-white/15 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white">
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>
      )}
      {status === "online" && (
        <div className="flex items-center gap-3 rounded-2xl border border-emerald-500/30 bg-emerald-950/95 p-4 text-emerald-100 shadow-2xl backdrop-blur-xl motion-safe:animate-in motion-safe:fade-in">
          <Wifi className="h-6 w-6 shrink-0 text-emerald-400" aria-hidden="true" />
          <p className="text-sm font-bold text-white">Връзката е възстановена!</p>
        </div>
      )}
    </div>
  );
};

export default OfflineStatusToast;
