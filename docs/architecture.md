# Architecture

AI Is Thick As Shit is a local, single-user content application. The source is organised as a React/Vite frontend, a FastAPI backend and an optional Remotion renderer. SQLite stores domain records; the local filesystem stores assets, render archives and exports.

## Application-owned workflow

```mermaid
flowchart LR
  A[Lesson or Experience] --> B[Draft copy and outline]
  B --> C[Human review]
  C --> D[Poster or carousel composition]
  D --> E[Approve and export]
  E --> F[Ready package]
  F --> G[Manual publication record]
```

Lessons hold reusable principles and may appear in multiple series episodes. Experiences hold independent structured stories and evidence. Their packages and approval records remain separate; the Content Planner combines their scheduling information.

AI calls perform narrow tasks such as suggesting angles, drafting captions or proposing a carousel outline. Pydantic validates structured responses before the application persists them. Provider adapters share timeout, retry and task-profile handling. The application owns state changes, record relationships, approval gates and export filenames.

## Versions and approvals

Approved versions are immutable. Regeneration produces a draft and invalidates the affected package approval. Poster packages require approved copy, the matching visual version and a successful export. Carousels also require outline and individual-slide approvals before carousel approval. Re-exporting an approved carousel reuses its saved files without asking AI to regenerate them.

Ready and Published are distinct states. Scheduling never publishes. Publication URLs are entered manually after publication outside the app.

## Rendering

Pillow composes fixed-size posters and 1080 × 1350 carousel slides from validated content, templates, annotations and mascot assets. Carousel exports include ordered PNGs, a ZIP, a multi-page PDF and caption text. Export writes use temporary locations before the final files are made available.

Motifs have separate rendering paths. Legacy diagrams can use deterministic drawing; the vector path validates SVG before rendering it through Remotion. Optional ComfyUI produces raster illustration backgrounds, with optional text labels rendered separately. Motif archives retain the selected render and generation/review metadata. Model review is advisory and does not replace human approval.

## Data and configuration

SQLAlchemy models and Alembic migrations define persistence. Seed loading validates related records together, creates missing defaults and preserves existing records on repeat runs. The public seeds contain three fictional lessons; no personal Experiences are imported automatically.

Provider credentials are read from the environment, not saved in SQLite. Local configuration, runtime databases, uploaded files and generated archives are excluded from Git. Only the explicitly bundled mascot assets and curated documentation exports are included.

## Verification boundaries

Backend tests cover migrations, seed transactions, workflow gates, approved-version preservation, provider failures and exports. Frontend tests cover selected navigation and editing interactions. Renderer checks cover label layout. These tests use controlled providers: live editorial and illustration quality still require visual and factual review.
