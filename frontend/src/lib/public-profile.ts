/** In place of a name: the account is deleted, or its owner has only stopped it. */
export const nameless = (hidden?: boolean) => (hidden ? "Скрит потребител" : "Изтрит потребител");

export const publicProfilePath = (username: string) => (
  `/users/${encodeURIComponent(username)}`
);
