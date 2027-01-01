import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Loader2, ShieldCheck, Undo2 } from "lucide-react";
import { useLocation, useNavigate } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { returnMyAccount } from "@/lib/api";

/** For the link in a letter: /login#return=<token>. A press is asked for, because mail programs open the links by themselves. */
export const ReturnAccount = () => {
  const { hash, pathname, search } = useLocation();
  const navigate = useNavigate();
  const [token] = useState(() => /^#return=(.+)$/.exec(hash)?.[1] ?? "");
  const back = useMutation({ mutationFn: () => returnMyAccount(token), onSuccess: () => navigate(`${pathname}${search}`, { replace: true }) });
  if (!token) return null;

  return (
    <div role="status" className="mb-6 rounded-2xl border border-primary/30 bg-primary/5 p-4 text-sm leading-relaxed sm:p-5">
      {back.data ? (
        <>
          <p className="flex items-center gap-2 text-base font-bold"><ShieldCheck className="h-5 w-5 text-primary" aria-hidden="true" />Профилът „{back.data.username}“ е върнат</p>
          <p className="mt-1">Влезте с него. Ако не вие сте го спрели, веднага сменете паролата си от „Профил“ → „Настройки“.</p>
        </>
      ) : (
        <>
          <p className="text-base font-bold">Да върнем ли профила ви?</p>
          <p className="mt-1">Името, коментарите и точките ви ще се виждат пак, а изтриването се отменя.</p>
          {back.error && <p role="alert" className="mt-2 font-semibold text-destructive">{back.error.message}</p>}
          <Button type="button" className="mt-3" onClick={() => back.mutate()} disabled={back.isPending}>
            {back.isPending ? <Loader2 className="mr-2 h-4 w-4 animate-spin motion-reduce:animate-none" /> : <Undo2 className="mr-2 h-4 w-4" aria-hidden="true" />}Върнете профила ми
          </Button>
        </>
      )}
    </div>
  );
};
