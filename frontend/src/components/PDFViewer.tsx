import { useCallback, useEffect, useRef, useState } from "react";
import { ExternalLink, Loader2, Minus, Plus } from "lucide-react";
import { Document, Page, pdfjs } from "react-pdf";
import "react-pdf/dist/Page/AnnotationLayer.css";
import "react-pdf/dist/Page/TextLayer.css";
import workerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";

import { Button } from "@/components/ui/button";

pdfjs.GlobalWorkerOptions.workerSrc = workerUrl; // from our own server

const ZOOMS = [0.75, 1, 1.25, 1.5, 2];

/** A page is drawn when it comes near the screen: a long document would otherwise fill the memory of a phone. */
const LazyPage = ({ number, width, ratio, root }: { number: number; width: number; ratio: number; root: HTMLElement | null }) => {
  const place = useRef<HTMLDivElement>(null);
  const [near, setNear] = useState(number <= 2);

  useEffect(() => {
    const observer = new IntersectionObserver(([entry]) => setNear(entry.isIntersecting), { root, rootMargin: "150% 0px" });
    if (place.current) observer.observe(place.current);
    return () => observer.disconnect();
  }, [root]);

  return (
    <div ref={place} className="mx-auto bg-white shadow-md" style={{ width, minHeight: width * ratio }}>
      {near && <Page pageNumber={number} width={width} loading={null} />}
    </div>
  );
};

const PDFViewer = ({ fileUrl }: { fileUrl: string }) => {
  const [root, setRoot] = useState<HTMLDivElement | null>(null);
  const [room, setRoom] = useState(0);
  const [pages, setPages] = useState(0);
  const [ratio, setRatio] = useState(1.414);
  const [zoom, setZoom] = useState(1);
  const width = Math.min(room, 900) * zoom;

  useEffect(() => {
    if (!root) return undefined;
    const observer = new ResizeObserver(([{ contentRect }]) => setRoom(Math.floor(contentRect.width)));
    observer.observe(root);
    return () => observer.disconnect();
  }, [root]);

  const opened = useCallback(async (document: { numPages: number; getPage: (number: number) => Promise<{ getViewport: (options: { scale: number }) => { width: number; height: number } }> }) => {
    const { width: across, height } = (await document.getPage(1)).getViewport({ scale: 1 });
    setRatio(height / across);
    setPages(document.numPages);
  }, []);

  const step = (by: number) => setZoom((now) => ZOOMS[Math.min(ZOOMS.length - 1, Math.max(0, ZOOMS.indexOf(now) + by))]);
  const elsewhere = (
    <Button asChild variant="outline" size="sm" className="gap-2">
      <a href={fileUrl} target="_blank" rel="noopener noreferrer"><ExternalLink className="h-4 w-4" aria-hidden="true" />Отворете в нов раздел</a>
    </Button>
  );

  return (
    <div className="flex h-full min-h-0 w-full flex-col bg-muted">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border bg-card px-3 py-2">
        <div className="flex items-center gap-1">
          <Button type="button" variant="ghost" size="icon" onClick={() => step(-1)} disabled={zoom === ZOOMS[0]} aria-label="Намали"><Minus className="h-4 w-4" aria-hidden="true" /></Button>
          <span className="w-12 text-center text-sm tabular-nums" aria-live="polite">{Math.round(zoom * 100)}%</span>
          <Button type="button" variant="ghost" size="icon" onClick={() => step(1)} disabled={zoom === ZOOMS[ZOOMS.length - 1]} aria-label="Увеличи"><Plus className="h-4 w-4" aria-hidden="true" /></Button>
          {pages > 0 && <span className="ml-2 text-sm text-muted-foreground">{pages === 1 ? "1 страница" : `${pages} страници`}</span>}
        </div>
        {elsewhere}
      </div>
      <div ref={setRoot} tabIndex={0} role="region" aria-label="Документ" className="min-h-0 flex-1 overflow-auto p-3 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring">
        <Document
          file={fileUrl}
          onLoadSuccess={opened}
          loading={<p role="status" className="flex items-center justify-center gap-2 py-16 text-muted-foreground"><Loader2 className="h-5 w-5 animate-spin motion-reduce:animate-none" aria-hidden="true" />Зареждане на документа…</p>}
          error={<div role="alert" className="space-y-4 py-16 text-center"><p>Документът не се отвори тук.</p>{elsewhere}</div>}
          className="space-y-3"
        >
          {room > 0 && Array.from({ length: pages }, (_, index) => <LazyPage key={index} number={index + 1} width={width} ratio={ratio} root={root} />)}
        </Document>
      </div>
    </div>
  );
};

export default PDFViewer;
