import { useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, ArrowUpRight, Link2 } from "lucide-react";
import { toast } from "sonner";
import { InteriorPage, InteriorSection } from "@/components/InteriorPage";
import { PhotoViewer } from "@/components/PhotoViewer";
import { GalleryPhoto } from "@/components/gallery/GalleryPhoto";
import { ContentSkeleton, QueryEmptyState, QueryErrorState } from "@/components/query/QueryStates";
import { Button } from "@/components/ui/button";
import { useSEO } from "@/hooks/use-seo";
import { getPost } from "@/lib/api";
import { formatSiteDate } from "@/lib/date-time";
import { albumFromPost, photoCountLabel } from "@/lib/gallery";

export default function GalleryAlbum() {
  const { id = "" } = useParams();
  const [photoIndex, setPhotoIndex] = useState(-1);
  const { data, isPending, isError, refetch } = useQuery({ queryKey: ["post", id], queryFn: () => getPost(id), staleTime: 5 * 60 * 1000 });
  const album = useMemo(() => data ? albumFromPost(data) : null, [data]);
  const slides = useMemo(() => album?.photos.map((photo, index) => ({
    src: photo.display_url || photo.image_url,
    alt: photo.alt_text || photo.title || `Снимка ${index + 1} — ${album.title}`,
  })) || [], [album]);
  useSEO({ title: album ? `${album.title} — Галерия` : "Галерия", description: album ? `${photoCountLabel(album.photos.length)} от „${album.title}“.` : "Снимки от училищния живот.", ogImage: album?.photos[0].display_url || album?.photos[0].image_url });

  const copyLink = async () => {
    try {
      await navigator.clipboard.writeText(new URL(`/gallery/${id}`, window.location.origin).href);
      toast.success("Връзката към албума е копирана.");
    } catch {
      toast.error("Копирайте връзката от адресната лента на браузъра.");
    }
  };

  return (
    <InteriorPage>
      <InteriorSection>
        <Button asChild variant="ghost" className="mb-6 -ml-3"><Link to="/gallery"><ArrowLeft className="size-4" aria-hidden="true" />Всички албуми</Link></Button>
        {isPending ? <ContentSkeleton label="Зареждане на албума" /> : isError ? <QueryErrorState title="Албумът не може да се зареди" onRetry={() => void refetch()} /> : !album ? (
          <QueryEmptyState art="photos" title="Албумът не е наличен" description="Публикацията не е достъпна или няма прикачени снимки. Разгледайте останалите албуми в галерията." />
        ) : <>
          <header className="mb-8">
            <p className="mb-3 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-muted-foreground"><time dateTime={album.date}>{formatSiteDate(album.date, { day: "numeric", month: "long", year: "numeric" })}</time><span aria-hidden="true">·</span><span>{photoCountLabel(album.photos.length)}</span></p>
            <h1 className="max-w-4xl break-words text-3xl font-bold tracking-tight sm:text-4xl">{album.title}</h1>
            <div className="mt-5 flex flex-wrap gap-3">
              <Button asChild variant="outline"><Link to={`/post/${album.id}`}>Към статията<ArrowUpRight className="size-4" aria-hidden="true" /></Link></Button>
              <Button variant="ghost" onClick={() => void copyLink()}><Link2 className="size-4" aria-hidden="true" />Копирайте връзка</Button>
            </div>
          </header>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 sm:gap-4 lg:grid-cols-4">
            {album.photos.map((photo, index) => <button key={photo.image_url} type="button" onClick={() => setPhotoIndex(index)} aria-label={`Отворете снимка ${index + 1}${photo.title ? `: ${photo.title}` : ""}`} className="group relative aspect-[4/3] overflow-hidden rounded-xl bg-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2">
              <GalleryPhoto photo={photo} alt={slides[index].alt} />
            </button>)}
          </div>
          <PhotoViewer slides={slides} index={photoIndex} onClose={() => setPhotoIndex(-1)} />
        </>}
      </InteriorSection>
    </InteriorPage>
  );
}
