# Deployment
## Static demo (free)
In the repository: **Settings → Pages → Source: GitHub Actions**, then **Actions → Deploy demo →
Run workflow**. It publishes to <https://abiramjee.github.io/patchbay/>.

## Full application
`Dockerfile` serves API and web app on `$PORT`. Any container host works. Set `COOKIE_SECURE=true`, and
mount a volume at `/srv/data` or set `DATABASE_URL` (PostgreSQL also needs a driver such as `psycopg`,
not yet included or tested). Free tiers often have no persistent disk, so accounts and projects would be
lost on restart. The full backend is **not currently hosted**.
