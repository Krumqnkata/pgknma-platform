import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Pencil } from 'lucide-react';
import { Link } from 'react-router-dom';

import { DeleteComment, EditComment } from '@/components/OwnComment';
import { ContentSkeleton, QueryEmptyState, QueryErrorState } from '@/components/query/QueryStates';
import { Button } from '@/components/ui/button';
import { Card, CardContent } from '@/components/ui/card';
import { useAuth } from '@/hooks/use-auth';
import { useSettings } from '@/hooks/use-settings';
import { getMyComments, type Comment } from '@/lib/api';
import { formatSiteDate } from '@/lib/date-time';

const MyComment = ({ comment, canWrite }: { comment: Comment; canWrite: boolean }) => {
  const [editing, setEditing] = useState(false);
  return (
    <Card className="transition-[box-shadow,border-color] hover:border-primary/25 hover:shadow-md">
      <CardContent className="p-4 sm:p-5">
        <p className="text-sm text-muted-foreground">
          <Link to={`/post/${comment.post_id}#comment-${comment.id}`} className="font-semibold text-foreground hover:text-primary hover:underline">{comment.post_title}</Link>
          <span className="block sm:inline"><span className="hidden sm:inline" aria-hidden="true"> · </span>{formatSiteDate(comment.created_at)}{comment.edited_at && ', поправен'}</span>
        </p>
        {editing ? <EditComment comment={comment} onClose={() => setEditing(false)} /> : (
          <>
            <p className="mt-2 whitespace-pre-wrap break-words [overflow-wrap:anywhere]">{comment.content}</p>
            <div className="mt-2 flex flex-wrap gap-1">
              {canWrite && <Button variant="ghost" size="sm" onClick={() => setEditing(true)}><Pencil className="h-4 w-4" aria-hidden="true" />Поправи</Button>}
              <DeleteComment comment={comment} answered={comment.reply_count ? 'yes' : comment.parent_id ? 'maybe' : 'no'} />
            </div>
          </>
        )}
      </CardContent>
    </Card>
  );
};

const MyCommentsList = () => {
  const { user } = useAuth();
  const { settings } = useSettings();
  const { data: comments, isLoading, isError, error, refetch } = useQuery<Comment[], Error>({ queryKey: ['my-comments'], queryFn: getMyComments });

  if (isLoading) return <ContentSkeleton variant="list" count={3} label="Зареждане на вашите коментари" />;
  if (isError) return <QueryErrorState message={error.message} onRetry={() => void refetch()} />;
  if (!comments?.length) {
    return (
      <QueryEmptyState art="comment" title="Нямате написани коментари" description="Имате мнение за някоя новина? Разговорът ви чака.">
        <Button asChild><Link to="/news">Към новините</Link></Button>
      </QueryEmptyState>
    );
  }
  return (
    <div className="space-y-4">
      {comments.map((comment) => <MyComment key={comment.id} comment={comment} canWrite={settings.enable_comments && !user?.writing_stopped} />)}
    </div>
  );
};

export default MyCommentsList;
