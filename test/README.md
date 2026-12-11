# FinAlly E2E tests

Playwright (TypeScript) end-to-end tests. They cover every scenario in PLAN.md §12 and use the `data-testid` contract in `planning/DECISIONS.md` §7. They assume `LLM_MOCK=true` (the chat tests check the mock replies in DECISIONS.md §6).

## Run in Docker (recommended)

From the repo root:

```bash
docker compose -f test/docker-compose.test.yml up --build --abort-on-container-exit --exit-code-from playwright
docker compose -f test/docker-compose.test.yml down -v
```

The `finally-app` service builds the production image, runs it with `LLM_MOCK=true` and a fresh tmpfs database at `/app/db`, and does not publish port 8000. The `playwright` service waits for the app's healthcheck, then runs the suite against `http://finally-app:8000` (not `app`: `.app` is an HSTS-preloaded TLD and Chromium would force https). The HTML report is written to `test/playwright-report/`.

## Run against a local app

Start the app on port 8000 with `LLM_MOCK=true`, then:

```bash
cd test
npm ci
npx playwright install chromium
npx playwright test                      # BASE_URL defaults to http://localhost:8000
BASE_URL=http://localhost:5173 npx playwright test   # e.g. against the Vite dev server
```

## Notes

- The app has one shared SQLite database, so tests run serially in one worker. Each test is independent of order: it sets up what it needs through the API (`tests/helpers.ts`) and asserts deltas, not absolute balances. The exact `$10,000.00` check runs only when the database is untouched, which is always true for the first test in a compose run.
- Tests assert DOM state (text, classes, `data-status`), never pixel colours.
