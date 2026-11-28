# web/ (Floor 3)

Next.js + TypeScript + Tailwind + shadcn/ui site, built in step 5.
It reads only the derived JSON in `web/data/` (copied from `out/` by `scripts/engine.ps1`),
so it deploys to Vercel with no database and never touches the raw data room.
