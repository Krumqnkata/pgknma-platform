import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';

import { ContentSkeleton, QueryEmptyState, QueryErrorState } from '@/components/query/QueryStates';
import SongMediaDisplay from '@/components/SongMediaDisplay';
import { SubmissionCard } from '@/components/SubmissionCard';
import { Button } from '@/components/ui/button';
import { deleteMySongSuggestion, getMySongSuggestions, type ApprovedSong } from '@/lib/api';

const MySongSuggestionsList = () => {
  const queryClient = useQueryClient();
  const { data: songs, isLoading, isError, error, refetch } = useQuery<ApprovedSong[], Error>({ queryKey: ['my-song-suggestions'], queryFn: getMySongSuggestions });

  if (isLoading) return <ContentSkeleton variant="list" count={3} label="Зареждане на предложенията за песни" />;
  if (isError) return <QueryErrorState message={error.message} onRetry={() => void refetch()} />;
  if (!songs?.length) {
    return (
      <QueryEmptyState art="bell" title="Нямате предложения" description="Звънецът чака вашата песен. Какво да звучи в междучасието?">
        <Button asChild><Link to="/bell-suggest">Предложете песен</Link></Button>
      </QueryEmptyState>
    );
  }

  const remove = async (song: ApprovedSong) => {
    await deleteMySongSuggestion(song.id);
    void queryClient.invalidateQueries({ queryKey: ['approvedSongs'] });
    await queryClient.invalidateQueries({ queryKey: ['my-song-suggestions'] });
  };
  return (
    <div className="space-y-4">
      {songs.map((song) => (
        <SubmissionCard
          key={song.id} title={song.title} kind={{ it: 'песента', gone: 'Песента е изтрита.' }} status={song.status} refusal={song.refusal} playingSince={song.playing_since}
          sentAt={song.submitted_at} votes={song.votes} onDelete={() => remove(song)}
        >
          <SongMediaDisplay link={song.link} title={song.title} />
        </SubmissionCard>
      ))}
    </div>
  );
};

export default MySongSuggestionsList;
