# Skill Search

Collect job listings, pull out the skills they ask for, and explore the results.

**[Try the live demo](https://0x-avi.github.io/skill-search/)**. It charts sample jobs. Collecting and parsing your own
needs the full app, below.

1. **Collect jobs** from LinkedIn's public job pages, using Playwright and headless Chromium.
   You can sign in to LinkedIn so that every filter works, or search without signing in.
2. **Parse details** such as skills, experience, pay and education, with instant text rules or an
   AI model (Groq or Ollama).
3. **Explore skills** in interactive charts. Click a skill to see only the jobs that ask for it.

## Run it

You need [uv](https://docs.astral.sh/uv/) and [Node.js](https://nodejs.org/) 22 or newer.

```sh
npm --prefix frontend install
npm --prefix frontend run build
uv run playwright install chromium
uv run skill-search
```

Then open http://localhost:8000. Sample data is included, so the charts work straight away.

For AI parsing with Groq, paste a key into the app, or copy `.env.example` to `.env` and add it
there. For Ollama, start it and download a model first, for example `ollama pull gemma3`.

## Host it

The interface, API, scraper and browser are one service in one container:

```sh
SKILL_SEARCH_PASSWORD=choose-a-long-one docker compose up --build
```

On a hosting provider, deploy the `Dockerfile` and:

- Set `SKILL_SEARCH_PASSWORD`. The browser asks for it (any user name works). The app refuses to
  start on a public address without it.
- Serve it over HTTPS, so the password is not sent in the clear. Most providers do this for you.
- Mount a persistent disk at `/app/data`, or collected jobs are lost on each deploy.
- Run one instance that stays awake. Running tasks are kept in memory. Serverless hosts will not
  work. Allow at least 1 GB of memory for Chromium.
- `PORT` is respected, and `/healthz` answers health checks without the password.

Everyone with the password shares the same files. LinkedIn may limit addresses in data centres more
than home ones. Ollama must be reachable from the container, so `localhost` will not work there.

## What to know about collecting jobs

- Searching while signed in is experimental. **Sign in to LinkedIn** opens a separate Chromium window where you sign in on LinkedIn itself. The
  app never sees your password. The session is kept in `~/.skill-search/linkedin`, which is as
  sensitive as a password; **Sign out** deletes it. This works only when the app runs on your own
  computer, not when it is hosted.
- LinkedIn can restrict accounts that collect jobs automatically. Keep signed-in searches small.
- Without a sign-in, LinkedIn applies only keywords, location, date posted and company. The app
  checks job type, work location and experience level itself, by reading each listing. Listings
  that do not state those are skipped.
- LinkedIn limits how fast its pages can be read. The app waits between pages, slows down when
  asked, and stops if refused. Whatever it collected is always saved.
- LinkedIn's user agreement restricts automated collection. Check that your use is allowed, keep
  the volume low, and take care with what you republish.
- LinkedIn can change its pages at any time. If collecting stops working, start with the selectors
  in `backend/skill_search/linkedin.py`.

## Develop

Run the API and the interface separately, so that interface edits reload at once:

```sh
uv run skill-search
npm --prefix frontend run dev
```

Checks:

```sh
uv run pytest
uv run ruff check backend
npm --prefix frontend run build
npm --prefix frontend test
```

The live demo is the same interface built without the server (`npm --prefix frontend run build:demo`).
GitHub Actions publishes it on every push to `main`. Its jobs are in `frontend/src/demo/jobs.json`.

| Path | What it holds |
| --- | --- |
| `backend/skill_search/browser.py` | Drives headless Chromium with Playwright |
| `backend/skill_search/linkedin.py` | Reads LinkedIn's public pages |
| `backend/skill_search/extract.py` | Text rules for skills, pay, experience and more |
| `backend/skill_search/llm.py` | AI parsing with DSPy |
| `backend/skill_search/tasks.py` | Background runs and their progress |
| `backend/skill_search/storage.py` | Files in `data/`, including those from older versions |
| `backend/skill_search/app.py` | The FastAPI app |
| `frontend/src/pages` | The three pages (Preact) |
| `frontend/src/components/charts` | Charts (D3) |
| `frontend/src/components/ui` | shadcn/ui components |
| `data/` | Sample data. New files go in ignored subfolders |
| `notebooks/` | Early experiments, not part of the app |

The interface uses Preact through its React compatibility layer, which is what lets shadcn/ui
components work unchanged. Add more with `npx shadcn@latest add <name>` inside `frontend`.
