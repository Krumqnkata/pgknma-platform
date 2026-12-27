import { useEffect, useId, useRef } from "react";
import { useLocation, useNavigate } from "react-router-dom";

/**
 * „Назад“ closes what is open over the page, a photo or a document, and does not leave the page.
 * While it is open there is one more record in the history of the browser, with the same address.
 */
export const useBackToClose = (open: boolean, close: () => void) => {
  const id = useId();
  const navigate = useNavigate();
  const location = useLocation();
  const isOver = (location.state as { over?: string } | null)?.over === id;
  const added = useRef(false);
  const now = useRef({ navigate, location, close });
  useEffect(() => { now.current = { navigate, location, close }; });

  useEffect(() => {
    const { navigate, location } = now.current;
    if (open && !added.current) {
      added.current = true;
      void navigate({ pathname: location.pathname, search: location.search, hash: location.hash }, { state: { ...(location.state as object | null), over: id }, preventScrollReset: true });
    } else if (!open && added.current) { // closed with its own button: the record goes, too
      added.current = false;
      void navigate(-1);
    }
  }, [id, open]);

  useEffect(() => {
    if (isOver || !added.current) return;
    added.current = false;
    now.current.close();
  }, [isOver]);
};
