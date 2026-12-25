import MarkdownRenderer from "@/components/MarkdownRenderer";
import type { Notification } from "@/lib/api";

/** Only the notices that the team writes have formatting. In the rest there are titles written by students. */
const NotificationText = ({ notification, className }: { notification: Notification; className?: string }) => (
  notification.category === "general"
    ? <MarkdownRenderer content={notification.html_text || notification.text || ""} className={className} />
    : <p className="text-sm leading-relaxed [overflow-wrap:anywhere]">{notification.text || notification.html_text}</p>
);

export default NotificationText;
