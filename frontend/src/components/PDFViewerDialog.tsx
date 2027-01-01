import { lazy, Suspense } from "react";
import { ExternalLink, Loader2 } from "lucide-react";

import SafePart from "@/components/SafePart";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { useBackToClose } from "@/hooks/use-back-to-close";

// Only a few posts have a document, so the reader comes when one is opened.
const PDFViewer = lazy(() => import("@/components/PDFViewer"));

/** The reader inside a page or a window: with a text while it comes and a way out if it does not. */
export const PDFFrame = ({ fileUrl }: { fileUrl: string }) => (
  <SafePart fallback={(
    <div role="alert" className="flex h-full flex-col items-center justify-center gap-4 p-6 text-center">
      <p>Прегледът не се зареди.</p>
      <Button asChild><a href={fileUrl} target="_blank" rel="noopener noreferrer"><ExternalLink className="h-4 w-4" aria-hidden="true" />Отворете документа</a></Button>
    </div>
  )}>
    <Suspense fallback={<p role="status" className="flex h-full items-center justify-center gap-2 text-muted-foreground"><Loader2 className="h-5 w-5 animate-spin motion-reduce:animate-none" aria-hidden="true" />Зареждане на документа…</p>}>
      <PDFViewer fileUrl={fileUrl} />
    </Suspense>
  </SafePart>
);

interface PDFViewerDialogProps {
  fileUrl: string | null;
  isOpen: boolean;
  onOpenChange: (open: boolean) => void;
  title?: string;
}

const PDFViewerDialog = ({ fileUrl, isOpen, onOpenChange, title = "Преглед на документ" }: PDFViewerDialogProps) => {
  useBackToClose(isOpen && Boolean(fileUrl), () => onOpenChange(false));
  if (!fileUrl) return null;

  return (
    <Dialog open={isOpen} onOpenChange={onOpenChange}>
      <DialogContent className="flex h-[90dvh] w-[95vw] max-w-5xl flex-col gap-0 overflow-hidden p-0 sm:p-0">
        <DialogHeader className="border-b p-4 pr-14 text-left sm:p-6 sm:pr-16">
          <DialogTitle className="[overflow-wrap:anywhere]">{title}</DialogTitle>
        </DialogHeader>
        <div className="min-h-0 flex-1"><PDFFrame fileUrl={fileUrl} /></div>
      </DialogContent>
    </Dialog>
  );
};

export default PDFViewerDialog;
