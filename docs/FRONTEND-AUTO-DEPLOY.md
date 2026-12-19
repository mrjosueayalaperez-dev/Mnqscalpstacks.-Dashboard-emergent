# Frontend auto-deploy — Cloudflare Pages

Goal: merge to `main` deploys the dashboard frontend automatically.
No manual Emergent publish. Emergent remains rollback until Dec 30, 2026.

## Cloudflare Pages settings (founder taps, walked one at a time)
1. dash.cloudflare.com -> Continue with Google
2. Workers & Pages -> Create -> Pages -> Connect to Git
3. Repository: Mnqscalpstacks.-Dashboard-emergent, branch: main
4. Root directory: `frontend`
5. Build command: `npm ci && npm run build`
6. Build output directory: `build`
7. Environment variable (public URL only, no secrets):
   `REACT_APP_BACKEND_URL=https://mnq-scalp-stacks-backend.onrender.com`

## Before cutover
- Preview passes phone test: login, refresh `/dashboard` (SPA fallback),
  teacher avatar present (hidden on `/operator` and `/admin`),
  paper data loads, $369 / $600 labels, broker NOT_CONNECTED.
- Render backend `CORS_ORIGINS` must include the exact `*.pages.dev`
  origin (change outside paper hours; re-verify armed/risk/feed after).
- Google login currently routes through the Emergent auth broker and
  needs a replacement decision before Emergent ends Dec 30, 2026.
  Email/password login is unaffected.
- TradingView webhook stays on its current URL until the founder
  4-point gate passes. Backend/paper untouched by this move.

## Rollback
Cloudflare Pages previous deployment, or stay on Emergent until Dec 30.
