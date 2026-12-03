"""Render fictional documentation examples through the real application services.

Uses fixed responses rather than a live model. Requires a new, isolated workspace.
No existing database or private assets are read. Run from backend with PYTHONPATH=.
"""
from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
import shutil

from alembic import command
from alembic.config import Config
from sqlalchemy import select

from app.ai.base import AIProvider, GenerationResult, ProviderHealth
from app.ai.registry import ProviderRegistry
from app.config import AppConfig, PROJECT_ROOT
from app.db import Database
from app.models import Experience, ExperiencePosterVersion
from app.schemas.carousel import CarouselGenerate
from app.services.experience_content_service import ExperienceContentService
from app.services.experience_carousel_service import ExperienceCarouselService
from app.services.seed_service import seed_database

CAPTION = {
    "hook": "Drafts need a review step.",
    "personal_context": "Fictional demo: a community newsletter assistant.",
    "what_happened": "A suggested event announcement is still a draft, even when it reads confidently.",
    "what_changed": "The example workflow checks inputs, creates a version and asks a person to approve it.",
    "takeaway": "Generate suggestions. Approve deliberately. Export the approved version.",
    "body": "Fictional demo — not a personal case study. A community newsletter assistant drafts an event announcement. The application validates the inputs, stores a draft and requires a person to review it. Only the approved version is exported. AI suggests; the application owns state; a person approves.",
}
MOTIF = {
    "kind": "agent_flow", "title": "A reviewable workflow",
    "nodes": [{"id": "draft", "label": "Draft", "role": "neutral"},
              {"id": "review", "label": "Review", "role": "neutral"},
              {"id": "export", "label": "Export", "role": "neutral"}],
    "edges": [{"source": "draft", "target": "review"}, {"source": "review", "target": "export"}],
    "accent_node": "review",
}
VISUAL = {
    "metaphor": "A draft passes through review before export.",
    "headline": "AI CAN DRAFT. YOU DECIDE.",
    "subheadline": "Review before export.",
    "template_suggestion": "Big Lesson", "desired_pose_tags": ["thinking"],
    "annotations": ["Suggestions need review", "Approval belongs to you"],
    "footer": "FICTIONAL DEMO · NEWSLETTER", "motif": MOTIF,
    "robot_composition": {"mode": "free", "position_x": 80, "position_y": 58, "scale": 1.5},
}
SLIDES = [
    ("AI CAN DRAFT. YOU DECIDE.", "A fictional community newsletter shows why a fluent draft still needs a review step.", "Fictional demo · not a personal case study", "hook", "statement"),
    ("START WITH A SMALL JOB", "An event announcement needs a date, a venue and a short description. The assistant suggests the wording.", "Give the model a bounded task", "context", "statement"),
    ("A DRAFT IS NOT APPROVAL", "Before: the first suggestion looks ready.\nAfter: a person checks the details before approving a version.", "Confidence is not a checked fact", "failure", "comparison"),
    ("BUILD THE REVIEW INTO THE FLOW", "1. Validate the required inputs.\n2. Save a draft version.\n3. Review the wording and facts.\n4. Export the approved version.", "The application owns each step", "fix", "process"),
    ("KEEP THE APPROVED VERSION", "Changes create a new draft. Downloading the approved artwork reuses the saved export instead of asking AI to recreate it.", "Repeat downloads should be predictable", "result", "statement"),
    ("AUTOMATE THE REPETITION. KEEP THE JUDGMENT.", "Let AI suggest the words. Let software manage the workflow. Let a person decide what is ready.", "Fictional example · real application exports", "takeaway", "takeaway"),
]
OUTLINE = {"title": "Fictional demo: review before export", "carousel_type": "story", "slides": [
    {"headline": h, "body": b, "annotation": a, "slide_role": role, "visual_type": visual, "desired_pose_tags": ["thinking"]}
    for h, b, a, role, visual in SLIDES
]}


class DemoProvider(AIProvider):
    """Supplies labelled fixture copy; never contacts a model or API."""
    name = "ollama"

    def __init__(self):
        self.responses = []

    async def generate_structured(self, **kwargs):
        return GenerationResult(content=self.responses.pop(0))

    async def generate_text(self, **kwargs):
        raise RuntimeError("This fixture only supplies structured responses")

    async def health_check(self, timeout_seconds=3):
        return ProviderHealth(configured=True, healthy=True, detail="Fixed fictional demo fixture", models=["demo-fixture"])

    async def list_models(self, timeout_seconds=5):
        return ["demo-fixture"]


async def build(workspace: Path, output: Path):
    workspace = workspace.resolve()
    output = output.resolve()
    # A new workspace is mandatory: never seed or migrate a user's existing database.
    workspace.mkdir(parents=True, exist_ok=False)
    shutil.copytree(PROJECT_ROOT / "data/assets", workspace / "assets")
    config = AppConfig(
        database_url=f"sqlite:///{workspace / 'demo.db'}", data_path=workspace,
        export_path=workspace / "exports", wordmark_path=workspace / "assets/wordmark/wordmark.png",
        seed_dir=PROJECT_ROOT / "seed", remotion_enabled=False,
    )
    migration = Config(str(PROJECT_ROOT / "alembic.ini"))
    migration.set_main_option("script_location", str(PROJECT_ROOT / "backend/alembic"))
    migration.set_main_option("sqlalchemy.url", config.database_url)
    command.upgrade(migration, "head")
    db = Database(config.database_url)
    provider = DemoProvider()
    try:
        with db.session() as session:
            seed_database(session, config)
            experience = Experience(
                key="fictional-newsletter-demo", title="Fictional demo: review before export",
                project="Fictional community newsletter", category="Demo workflow", status="draft",
                summary="An invented scenario for demonstrating the content studio; not a personal event.",
                what_i_was_trying_to_do="Fictional scenario: prepare a community event announcement.",
                what_went_wrong="A generated suggestion has not yet been reviewed.",
                what_i_tried="Use an explicit draft and approval workflow.",
                what_fixed_it="Validate inputs, review a version and export only after approval.",
                why_fix_worked="Application state separates suggestions from approved content.",
                what_i_learned="This is illustrative content, not a measured outcome.",
            )
            session.add(experience); session.commit()
            content = ExperienceContentService(session, ProviderRegistry([provider]), config)
            poster_package = content.create(experience.id, "poster")
            provider.responses = [CAPTION]
            await content.generate_caption(poster_package.id)
            package = content.get(poster_package.id)
            content.approve_caption(package.id, package.current_caption_version_id)
            provider.responses = [VISUAL]
            await content.generate_poster(package.id)
            version_id = package.current_visual_version_id
            content.approve_poster(package.id, version_id)
            content.export(package.id, version_id)
            content.approve_package(package.id)
            poster = session.get(ExperiencePosterVersion, version_id)
            output.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(poster.export_path, output / "poster.png")

            carousel_package = content.create(experience.id, "carousel")
            carousel = ExperienceCarouselService(content)
            provider.responses = [OUTLINE]
            collection = await carousel.generate(carousel_package.id, CarouselGenerate(carousel_type="story", slide_count=6))
            provider.responses = [CAPTION]
            await content.generate_caption(carousel_package.id)
            package = content.get(carousel_package.id)
            content.approve_caption(package.id, package.current_caption_version_id)
            carousel.approve_outline(package.id, collection.id)
            for row in collection.slides:
                carousel.approve_slide(package.id, collection.id, row.id)
            carousel.approve(package.id, collection.id)
            exported = carousel.export(package.id, collection.id)
            content.approve_package(package.id)
            for name in ["carousel.pdf"] + [f"slide-{i:02d}.png" for i in range(1, 7)]:
                shutil.copyfile(carousel.download(package.id, collection.id, name), output / name)
            (output / "demo-copy.json").write_text(json.dumps({"fictional": True, "generation": "Fixed responses; application approval and rendering services", "caption": CAPTION, "poster": VISUAL, "carousel": OUTLINE}, indent=2) + "\n")
            print("Rendered one poster and six carousel slides through application services.")
            print("No external AI calls. Isolated demo database:", workspace / "demo.db")
    finally:
        db.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    asyncio.run(build(args.workspace, args.output))
