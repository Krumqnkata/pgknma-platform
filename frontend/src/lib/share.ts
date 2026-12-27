export const getPostShareUrl = (postId: number | string) => (
  new URL(`/post/${postId}`, window.location.origin).toString()
);

export const getEventShareUrl = (eventId: number) => (
  new URL(`/events?event=${eventId}`, window.location.origin).toString()
);
