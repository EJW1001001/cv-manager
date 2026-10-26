# CV Manager - frontend

React 19 + TypeScript + Vite single-page app for CV Manager. See the
[root README](../README.md) for setup and [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md)
for how it talks to the backend.

```bash
npm ci              # install exact locked versions
npm run dev         # http://localhost:5173 (proxies /api to http://127.0.0.1:8000)
npm run typecheck   # tsc --noEmit for app + vite config
npm run lint        # oxlint
npm test            # vitest (pure helpers and the fetch client)
npm run build       # type-check + production bundle in dist/
```

Layout:

- `src/api/` - fetch wrapper (`client.ts`) and one React Query hook module per backend router.
- `src/types/` - TypeScript mirrors of the backend's Pydantic response models.
- `src/pages/<section>/` - one folder per route; page-specific hooks live next to the page.
- `src/components/layout/AppShell.tsx` - top navigation and route outlet.
- `src/theme/tokens.ts` - colours shared by Tailwind classes and Recharts.
