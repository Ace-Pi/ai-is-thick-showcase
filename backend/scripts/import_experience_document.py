"""Idempotently import the 30 Demo Studio retrospective records as Experiences.

Usage: PYTHONPATH=. ../.venv/bin/python scripts/import_experience_document.py /path/to/source.docx
"""
from pathlib import Path
import sys
from sqlalchemy import select
from app.config import get_config
from app.db import Database
from app.models.experience import Experience, ExperienceEvidence
from import_lesson_document import commit_sha, parse_sections

def import_document(path: Path, database_url: str | None = None) -> tuple[int, int]:
    path = path.resolve()
    sections = parse_sections(path)
    if set(sections) != set(range(1, 31)):
        raise RuntimeError("Expected exactly the 30 numbered Demo Studio source sections")
    database = Database(database_url or get_config().database_url); created = evidence = 0
    with database.session() as session:
        for number, section in sections.items():
            key = f"demo-{number:02d}"
            item = session.scalar(select(Experience).where(Experience.key == key))
            if item is None:
                item = Experience(key=key, title=section["heading"], project="Demo Studio", category="AI engineering", summary=section.get("what_learned"), what_i_was_trying_to_do=section.get("trying_to_do"), what_went_wrong=section.get("what_went_wrong"), what_i_tried=section.get("what_tried"), what_fixed_it=section.get("what_fixed_it"), why_fix_worked=section.get("why_fix_worked"), what_i_learned=section.get("what_learned"), where_used=section.get("where_used"), status="draft", evidence_strength="recorded")
                session.add(item); session.flush(); created += 1
            if not session.scalar(select(ExperienceEvidence.id).where(ExperienceEvidence.experience_id == item.id, ExperienceEvidence.file_path == str(path))):
                session.add(ExperienceEvidence(experience_id=item.id, type="document", title="AI Is Thick As Shit — fictional demo lessons", reference=f"Source experience {number:02d}: {section['heading']}", description=section["excerpt"], commit_sha=commit_sha(section.get("source_reference")), file_path=str(path))); evidence += 1
        session.commit()
    database.dispose(); return created, evidence

if __name__ == "__main__":
    path=Path(sys.argv[1]).resolve() if len(sys.argv)==2 else None
    if not path or not path.is_file(): raise SystemExit("Pass an existing source .docx path")
    created, evidence = import_document(path); print(f"Created {created} experiences; attached {evidence} source records.")
