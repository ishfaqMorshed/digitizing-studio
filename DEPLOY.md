# This repository is what Vercel builds

It is a copy of `digitizing-studio`, made by Vercel's import on 11 Dec 2026. Vercel builds the `main` branch of this copy and shows it at https://digitizing-studio1.vercel.app.

- Work happens in `digitizing-studio`. A release brings this copy up to it.
- On Vercel's free plan a commit is built only when its author is the owner's GitHub account. A commit pushed from a computer without that identity is blocked, so a release is merged or committed here on GitHub's site.
- The app needs two settings in Vercel (Environment Variables): `SUPABASE_URL` and `SUPABASE_PUBLISHABLE_KEY`. Without them it answers "not set up". How it all works: "Online" in README.md.
