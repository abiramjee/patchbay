import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: 'e2e',
  use: { baseURL: 'http://127.0.0.1:8765' },
  webServer: {
    command: 'rm -f /tmp/patchbay-e2e.db; DATABASE_URL=sqlite:////tmp/patchbay-e2e.db STATIC_DIR=frontend/dist ${PYTHON:-.venv/bin/python} -m uvicorn --factory app.main:create_app --app-dir backend --port 8765',
    cwd: '..',
    url: 'http://127.0.0.1:8765/api/health',
  },
})
