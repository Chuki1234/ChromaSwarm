<!-- BEGIN:nextjs-agent-rules -->

## This is NOT the Next.js you know

This version has breaking changes — APIs, conventions, and file structure may all differ from your training data. Read the relevant guide in `node_modules/next/dist/docs/` (resolved from this file's directory; in monorepos the `next` package may not be visible from the repo root) before writing any code. Heed deprecation notices.

This block is written and re-added by `next dev` — verify at `node_modules/next/dist/server/lib/generate-agent-files.js`. Removing it from a diff only re-creates the uncommitted change; committing it with your work keeps the tree clean.

<!-- END:nextjs-agent-rules -->

## Frontend conventions requested by the user

- For new or redesigned UI components, combine the installed, relevant frontend/design
  skills with the shadcn/ui components already in `src/components/ui`. Read the relevant
  skill before applying it; prefer `frontend-ui-engineering` for product controls and
  `awesome-design-md` when a visual reference is involved. Use `design-taste-frontend`
  where its scope fits (landing pages/redesigns), rather than applying marketing-page
  rules indiscriminately to this workflow UI.
- These conventions apply equally to Creative and Clone. Prefer shared components
  over separate implementations per mode. Keep Chroma's tokens and Lucide icons.
- Use the user's supplied screenshots as the primary reference when provided.
  Document component structure and meaningful visual/interaction choices in
  `../docs/07_STUDIO_UI.md`. Verify responsive layout and keyboard behavior in a browser.
- The shared `ChatComposer` and its attachment menu/cards live in `chat-composer.tsx`
  and `chat-attachments.tsx`. Keep draft persistence and sending in the attachment hook;
  preserve upload, reload, retry and removal behavior when changing their presentation.
