# Frontend guidelines

## Structure
- `src/pages/` are the routes, `src/components/` the reusable parts (shadcn/Radix + Tailwind), `src/hooks/` and `src/lib/` the shared logic. `App.tsx` wires the routes, `main.tsx` starts React.
- Styles: `src/index.css` and `tailwind.config.ts`. Files served as they are: `public/`.
- `src/admin-editor/` is the text editor of the Django admin. It has its own build.
- Import with `@/`. `@site-content` is `backend/blog/site_content.json`.

## Rules that are easy to miss
- Never write a public text straight into React. It goes in `site_content.json` and `DOCUMENTS` and is shown with `<SiteText>` or `useSiteContent()`. See `backend/docs/SITE_CONTENT.md`, which also says what stays in code.
- A switch or a limit comes from `/api/site-status/` (`SiteSettings` in the admin).
- Texts from people go through `MarkdownRenderer` or stay plain text. Never put them in the page as HTML.
- The cookie banner keeps its "Отказвам" button.
- The heavy parts (PDF, video, editor, charts) are loaded only when they are opened.

## Commands
- `npm ci`, `npm run dev`, `npm run build`, `npm run lint`
- `npx tsc --noEmit -p tsconfig.app.json`
- `npm test` for the unit tests (`*.spec.ts(x)` beside the code)
- `npx playwright test` for the browser tests in `tests/e2e/`. `PW_CHANNEL=chrome` uses the Chrome of this computer.
- `npm run build:editor` after a change in `src/admin-editor/`. The result is in the repository and CI compares it.

## Style
- Function components and hooks, 2 spaces, PascalCase for components, camelCase for the rest.
- Every push to `main` goes live by itself, so check on a phone and a desktop size, in both themes, before merging.
