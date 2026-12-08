# API

Writes require the header `X-Patchbay: 1`. Full schemas: `/docs` on a running server.

| Method | Path |
|---|---|
| GET | `/api/health` |
| POST | `/api/auth/register` |
| POST | `/api/auth/login` |
| POST | `/api/auth/logout` |
| GET | `/api/me` |
| GET | `/api/projects` |
| POST | `/api/projects` |
| GET | `/api/projects/{project_id}` |
| DELETE | `/api/projects/{project_id}` |
| GET | `/api/projects/{project_id}/search` |
| POST | `/api/projects/{project_id}/ask` |
| GET | `/api/activity` |
