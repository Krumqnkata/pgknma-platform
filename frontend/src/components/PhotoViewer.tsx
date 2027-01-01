import { useEffect, useRef } from "react";
import Lightbox, { type Slide } from "yet-another-react-lightbox";
import Counter from "yet-another-react-lightbox/plugins/counter";
import Fullscreen from "yet-another-react-lightbox/plugins/fullscreen";
import Thumbnails from "yet-another-react-lightbox/plugins/thumbnails";
import Zoom from "yet-another-react-lightbox/plugins/zoom";
import "yet-another-react-lightbox/styles.css";
import "yet-another-react-lightbox/plugins/counter.css";
import "yet-another-react-lightbox/plugins/thumbnails.css";

import { useBackToClose } from "@/hooks/use-back-to-close";

const LABELS = {
  Close: "Затворете", Next: "Следваща снимка", Previous: "Предишна снимка", "Zoom in": "Увеличете", "Zoom out": "Намалете",
  "Enter Fullscreen": "Цял екран", "Exit Fullscreen": "Изход от цял екран",
};
const SAFE_AREA = "env(safe-area-inset-top, 0) env(safe-area-inset-right, 0) env(safe-area-inset-bottom, 0) env(safe-area-inset-left, 0)";

interface PhotoViewerProps {
  slides: Slide[];
  /** Which photo is open; -1 when none is. */
  index: number;
  onClose: () => void;
  /** A row with all the photos at the bottom. */
  thumbnails?: boolean;
}

/** One photo on the whole screen, the same in a post, an album and a page. „Назад“ on a phone closes it. */
export const PhotoViewer = ({ slides, index, onClose, thumbnails = false }: PhotoViewerProps) => {
  const isOpen = index >= 0;
  const last = useRef(0); // stays on the screen while the window fades away
  useEffect(() => { if (isOpen) last.current = index; }, [index, isOpen]);
  useBackToClose(isOpen, onClose);

  return (
    <Lightbox
      open={isOpen}
      close={onClose}
      index={isOpen ? index : last.current}
      slides={slides}
      carousel={{ preload: 1 }}
      plugins={thumbnails ? [Zoom, Fullscreen, Thumbnails, Counter] : [Zoom, Fullscreen, Counter]}
      thumbnails={{ height: 60, gap: 8 }}
      labels={LABELS}
      styles={{ container: { padding: SAFE_AREA } }}
      className="z-50"
    />
  );
};
