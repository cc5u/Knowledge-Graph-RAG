# figma-make-app

React + Vite + Tailwind CSS project running inside Figma Make.

## Development Server

A Vite development server is **always running** on `$PORT` (default 8443). You don't need to start it manually.

- Preview URL: The user can access the running app through the preview panel
- Hot reload: Changes to source files are reflected immediately

## Key Files

- `src/App.tsx` - Main application component
- `src/main.tsx` - React entry point
- `src/api/` - All back-end communication (see `API_CONTRACT.md`)
- `src/index.css` - Global styles and Tailwind CSS import
- `package.json` - Dependencies and scripts
- `vite.config.ts` - Vite configuration
- `.mise.toml` - Toolchain versions (Node.js, pnpm)

## Back-end

Components never call `fetch` directly — everything goes through `src/api/`.
`API_CONTRACT.md` documents the endpoints and payloads. With
`VITE_API_BASE_URL` unset (`.env.local`), the app runs against the in-browser
mock in `src/api/mockBackend.ts`, so the UI is fully demo-able with no server.

## Styling

This project uses **Tailwind CSS v4** for styling. Use Tailwind utility classes directly in JSX. Tailwind is loaded via the Vite plugin — no PostCSS config needed.
