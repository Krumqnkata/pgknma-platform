import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';

import { AuthenticatedImage } from '@/components/AuthenticatedImage';
import { ContentSkeleton, QueryEmptyState, QueryErrorState } from '@/components/query/QueryStates';
import { SubmissionCard } from '@/components/SubmissionCard';
import { Button } from '@/components/ui/button';
import { deleteMyMeme, getMyMemes, type Meme } from '@/lib/api';

const MyMemesList = () => {
  const queryClient = useQueryClient();
  const { data: memes, isLoading, isError, error, refetch } = useQuery<Meme[], Error>({ queryKey: ['my-memes'], queryFn: getMyMemes });

  if (isLoading) return <ContentSkeleton count={3} label="Зареждане на вашите мемета" />;
  if (isError) return <QueryErrorState message={error.message} onRetry={() => void refetch()} />;
  if (!memes?.length) {
    return (
      <QueryEmptyState art="meme" title="Нямате качени мемета" description="Сещате ли се за смешен момент от училище? Време е целият клас да го види.">
        <Button asChild><Link to="/meme-of-the-week">Качете меме</Link></Button>
      </QueryEmptyState>
    );
  }

  const remove = async (meme: Meme) => {
    await deleteMyMeme(meme.id);
    void queryClient.invalidateQueries({ queryKey: ['memes'] });
    await queryClient.invalidateQueries({ queryKey: ['my-memes'] });
  };
  return (
    <div className="space-y-4">
      {memes.map((meme) => (
        <SubmissionCard
          key={meme.id} title={meme.title} kind={{ it: 'мемето', gone: 'Мемето е изтрито.' }} status={meme.status} refusal={meme.refusal}
          sentAt={meme.created_at} votes={meme.votes} onDelete={() => remove(meme)}
        >
          <AuthenticatedImage src={meme.image_url} alt={meme.title} className="max-h-96 w-auto rounded-2xl border border-border/60 shadow-sm" />
        </SubmissionCard>
      ))}
    </div>
  );
};

export default MyMemesList;
