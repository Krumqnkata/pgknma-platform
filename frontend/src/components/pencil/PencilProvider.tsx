import { lazy, Suspense, useCallback, useMemo, useState, type ReactNode } from "react";

import { PencilContext, type PencilRights, type PencilText } from "@/contexts/pencil-context";

const PencilDialog = lazy(() => import("@/components/pencil/PencilDialog"));

/** The pencil of the staff: while it is on, a text of the site opens for changing when it is pressed. */
export const PencilProvider = ({ children }: { children: ReactNode }) => {
  const [on, setOn] = useState(false);
  const [rights, setRights] = useState<PencilRights | null>(null);
  const [text, setText] = useState<PencilText | null>(null);

  const may = useCallback((target: string) => Boolean(rights?.[target.split(":")[0] as keyof PencilRights]), [rights]);
  const value = useMemo(() => ({ on, setOn, setRights, may, open: setText }), [on, may]);

  return (
    <PencilContext.Provider value={value}>
      {children}
      {text && <Suspense fallback={null}><PencilDialog text={text} waits={Boolean(rights?.post_waits) && text.target.startsWith("post:")} onClose={() => setText(null)} /></Suspense>}
    </PencilContext.Provider>
  );
};
