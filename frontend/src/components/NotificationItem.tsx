import type { MouseEvent } from 'react';
import { Archive, Check, ChevronRight } from 'lucide-react';

import NotificationText from '@/components/NotificationText';
import type { Notification } from '@/lib/api';
import { formatSiteDateTime } from '@/lib/date-time';

const formatDate = (dateString: string) => {
  try {
    return formatSiteDateTime(dateString, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
  } catch {
    return '';
  }
};

interface NotificationItemProps {
  notification: Notification;
  isUnread: boolean;
  isArchiving?: boolean;
  onOpen: () => void;
  onRead: () => void;
  onArchive: (event: MouseEvent) => void;
}

/** One notice in the bell, and next to its form in the admin. */
const NotificationItem = ({ notification, isUnread, isArchiving = false, onOpen, onRead, onArchive }: NotificationItemProps) => (
  <div
    onClick={() => notification.action_url ? onOpen() : onRead()}
    onKeyDown={(event) => {
      if (event.target !== event.currentTarget) return; // the key was for a button inside
      if ((event.key === 'Enter' || event.key === ' ') && notification.action_url) {
        event.preventDefault();
        onOpen();
      }
    }}
    role={notification.action_url ? 'link' : undefined}
    tabIndex={notification.action_url ? 0 : undefined}
    className={`relative p-4 flex gap-3 transition-colors duration-200 hover:bg-accent/40 ${isUnread ? 'bg-primary/5' : ''} ${notification.action_url || isUnread ? 'cursor-pointer' : ''}`}
  >
    {isUnread && (
      <span className="absolute left-1.5 top-5 w-2 h-2 bg-primary rounded-full shadow-[0_0_8px_rgba(var(--primary),0.8)] animate-pulse" />
    )}
    <div className="flex-1 space-y-1 pl-1">
      <NotificationText
        notification={notification}
        className="text-sm leading-relaxed prose prose-sm dark:prose-invert break-words max-w-full [&_p]:my-1 [&_ul]:my-1 [&_li]:my-0.5 [&_a]:text-primary [&_a]:underline [&_a]:hover:text-primary/80"
      />
      {notification.created_at && (
        <p className="text-[10px] text-muted-foreground/80">
          {formatDate(notification.created_at)}
        </p>
      )}
    </div>
    <div className="mt-0.5 flex shrink-0 flex-col items-center gap-1">
      <button
        type="button"
        onClick={onArchive}
        title="Архивирайте известието"
        aria-label="Архивирайте известието"
        disabled={isArchiving}
        className="flex h-7 w-7 items-center justify-center rounded-full text-muted-foreground/60 transition-colors hover:bg-primary/10 hover:text-primary disabled:opacity-50"
      >
        <Archive className="h-3.5 w-3.5" />
      </button>
      {isUnread && !notification.action_url && (
        <button
          type="button"
          onClick={(event) => {
            event.stopPropagation();
            onRead();
          }}
          title="Маркирайте като прочетено"
          aria-label="Маркирайте като прочетено"
          className="flex h-7 w-7 items-center justify-center rounded-full text-muted-foreground/60 transition-colors hover:bg-primary/10 hover:text-primary"
        >
          <Check className="h-3.5 w-3.5" />
        </button>
      )}
      {notification.action_url && (
        <ChevronRight className="h-4 w-4 text-muted-foreground" aria-hidden="true" />
      )}
    </div>
  </div>
);

export default NotificationItem;
