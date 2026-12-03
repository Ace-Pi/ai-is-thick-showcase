# AI Is Thick As Shit

A local content studio that turns engineering lessons into reviewed social posts, posters and carousels.

**AI suggests. The application validates, versions and renders. A person approves.**

This repository is a standalone portfolio edition of a working personal project. It includes the application source, tests, fictional starter lessons and selected mascot assets. Personal databases, source documents, private project records and development history are excluded.

## See what it builds

![A poster exported by the application](docs/showcase/poster.png)

[Download the poster PNG](docs/showcase/poster.png) · [Read the six-page carousel PDF](docs/showcase/carousel.pdf)

| Carousel: the problem | Carousel: the approach | Carousel: the takeaway |
| --- | --- | --- |
| ![Carousel opening slide](docs/showcase/slide-01.png) | ![Carousel process slide](docs/showcase/slide-04.png) | ![Carousel final slide](docs/showcase/slide-06.png) |

[All six carousel slides](docs/showcase/) are available as PNGs.

The exported examples use a **fictional community newsletter scenario**, not a personal case study or measured result. Their copy is deliberately supplied as a fixed demo fixture, then passed through the app's versioning, approval and rendering services. These examples demonstrate the application workflow and output formats; they are not evidence of a particular AI model's writing quality.

## Inside the app

![Lesson library with fictional starter content](docs/screenshots/lessons.png)

![Poster controls and live preview](docs/screenshots/poster-studio.png)

![Carousel editor and slide preview](docs/screenshots/carousel-studio.png)

## What I built

- **Two content tracks:** reusable Lessons and independent Experiences with structured stories and evidence.
- **Guided drafting:** angles, briefs and LinkedIn/X copy, with focused AI tasks and editable suggestions.
- **Visual editing:** poster templates, mascot poses, annotations, composition controls and previews.
- **Carousel Studio:** ordered 4–8-slide stories, comparisons and technical breakdowns with PNG, ZIP and PDF export.
- **Versioned approval:** approved content is locked; changes create a new draft. Ready packages require the matching approvals and exports.
- **Shared planning:** one calendar for both tracks, plus manual publication links. The app does not publish to social platforms.
- **Provider support:** Ollama, OpenAI-compatible Chat Completions and Anthropic, with structured validation and bounded retries.

The backend uses FastAPI, SQLAlchemy, Pydantic and SQLite. The frontend uses React, TypeScript, Vite and Tailwind. Pillow renders posters and carousel slides; Remotion handles supported motifs and labels. Optional ComfyUI generation produces illustrated motif backgrounds.

Read [the architecture guide](docs/architecture.md) for the workflow and design decisions.

## Run locally

Requirements: **Python 3.12+**, **uv**, **Node.js 22 LTS** and npm.

```bash
git clone https://github.com/Ace-Pi/ai-is-thick-showcase.git
cd ai-is-thick-showcase
./start.sh
```

Open **http://localhost:3045**. The launcher installs Python dependencies, migrates the database, seeds three fictional lessons and starts the frontend and API. It installs frontend dependencies if absent. Press `Ctrl+C` to stop both services.

The database and new exports are stored locally under `data/` and are ignored by Git. Repeating the seed step preserves existing records. No personal Experiences or content packages are preloaded.

The library, editors and stored-data workflows run locally. AI generation requires a configured provider. Showcase PNGs and the PDF can be viewed on GitHub without installing anything.

### AI and optional illustration services

Copy `.env.example` to `.env` only if you need configuration overrides. Keep credentials in that uncommitted file.

- **Ollama:** start your local Ollama service, then select installed models for the task profiles in Settings. The seeded model names are examples; install/select models suitable for your hardware. Motif review requires a model that accepts images.
- **OpenAI-compatible:** set `AIT_OPENAI_API_KEY` and optionally `AIT_OPENAI_BASE_URL`.
- **Anthropic:** set `AIT_ANTHROPIC_API_KEY` and optionally `AIT_ANTHROPIC_BASE_URL`.

Using a remote AI provider sends the selected task's content to that provider. Keep private source material local unless you intend to share it with the configured provider. Credentials remain environment-only.

For Remotion rendering, install its dependencies with `npm --prefix renderer ci`. For illustrated Auto motifs, ComfyUI and the workflow's models must also be available. See the [renderer guide](renderer/README.md). Basic editing and the deterministic demo exports do not require ComfyUI.

### Run services separately

```bash
uv sync --dev
uv run alembic upgrade head
uv run --directory backend python -m app.cli seed
uv run uvicorn app.main:app --app-dir backend --port 3046
```

In another terminal:

```bash
npm --prefix frontend ci
npm --prefix frontend run dev
```

## Verification

```bash
uv run pytest
npm --prefix frontend test
npm --prefix frontend run build
node --test renderer/src/label-layout.test.mjs
```

To recreate the exported fictional examples in an isolated workspace:

```bash
uv run --directory backend python -m scripts.build_showcase --workspace /tmp/ai-is-thick-demo --output ../docs/showcase
```

The workspace must be new. This command uses fixed demo responses and makes no external AI calls. It creates its own migrated database and copies only the bundled assets. It does not use an existing application database.

## Current boundaries

This is a local, single-user application, with no authentication or public hosting setup. Model quality and GPU requirements depend on your provider and hardware. Automated tests verify workflow behaviour and rendering contracts; they do not prove that generated copy or illustrations are accurate. Review generated content before approving it.

The public edition checks are recorded in [verification notes](docs/verification.md).

## Source and artwork

Published for inspection as portfolio work. No open-source reuse licence is granted. Code, branding and showcase artwork remain reserved, subject to any applicable third-party rights. Dependencies retain their own licences. See [NOTICE.md](NOTICE.md).
