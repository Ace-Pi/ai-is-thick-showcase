"""Import source-backed lesson narratives from the Demo Studio retrospective document.

This is deliberately a conservative, repeatable import.  It only fills empty
narrative fields and records the exact document section used as evidence, so it
never replaces work added in the studio.

Usage:
    PYTHONPATH=. ../.venv/bin/python scripts/import_lesson_document.py \
      /absolute/path/to/sample-lessons.docx
"""

from __future__ import annotations

import re
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree

from sqlalchemy import select

from app.config import get_config
from app.db import Database
from app.models.evidence import Evidence
from app.models.lesson import Lesson


DOCUMENT_TITLE = "AI Is Thick As Shit — fictional demo lessons"
NARRATIVE_FIELDS = {
    "trying_to_do": "What I was trying to do",
    "what_went_wrong": "What went wrong",
    "what_tried": "What I tried",
    "what_fixed_it": "What fixed it",
    "why_fix_worked": "Why the fix worked",
    "what_learned": "What I learned",
    "where_used": "Where I used it",
}

# Demo lesson keys map to numbered sample document sections.
SOURCE_LESSON_BY_KEY = {
    'demo-validate-inputs': 1,
    'demo-review-drafts': 2,
    'demo-reuse-exports': 3,
}


def document_paragraphs(path: Path) -> list[str]:
    """Read DOCX paragraph text without modifying the supplied document."""
    namespace = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    with zipfile.ZipFile(path) as archive:
        root = ElementTree.fromstring(archive.read("word/document.xml"))
    paragraphs: list[str] = []
    for paragraph in root.iter(f"{namespace}p"):
        text = "".join(node.text or "" for node in paragraph.iter(f"{namespace}t")).strip()
        if text:
            paragraphs.append(text)
    return paragraphs


def parse_sections(path: Path) -> dict[int, dict[str, str | None]]:
    paragraphs = document_paragraphs(path)
    starts = [
        (index, int(match.group(1)))
        for index, value in enumerate(paragraphs)
        if (match := re.match(r"^(\d{2})\. AI Is Thick\.", value))
    ]
    sections: dict[int, dict[str, str | None]] = {}
    for current, (start, number) in enumerate(starts):
        end = starts[current + 1][0] if current + 1 < len(starts) else len(paragraphs)
        values = paragraphs[start:end]
        field_values: dict[str, str | None] = {}
        for field, label in NARRATIVE_FIELDS.items():
            try:
                label_index = values.index(label)
            except ValueError:
                field_values[field] = None
            else:
                field_values[field] = values[label_index + 1] if label_index + 1 < len(values) else None

        first_label_index = next(
            (index for index, value in enumerate(values) if value in NARRATIVE_FIELDS.values()),
            len(values),
        )
        source_reference = " ".join(values[1:first_label_index]).strip()
        field_values["heading"] = values[0]
        field_values["source_reference"] = source_reference
        field_values["excerpt"] = "\n".join(values)
        sections[number] = field_values
    return sections


def commit_sha(reference: str | None) -> str | None:
    if reference is None:
        return None
    match = re.search(r"\b[0-9a-f]{7,40}\b", reference, flags=re.IGNORECASE)
    return match.group(0) if match else None


def import_document(document_path: Path) -> tuple[int, int, int]:
    sections = parse_sections(document_path)
    missing = sorted(set(SOURCE_LESSON_BY_KEY.values()) - set(sections))
    if missing:
        raise RuntimeError(f"The document is missing expected lesson sections: {missing}")

    database = Database(get_config().database_url)
    filled_fields = 0
    attached_evidence = 0
    matched_lessons = 0
    with database.session() as session:
        lessons = session.scalars(select(Lesson).order_by(Lesson.id)).all()
        for lesson in lessons:
            source_number = SOURCE_LESSON_BY_KEY.get(lesson.key)
            if source_number is None:
                continue
            section = sections[source_number]
            matched_lessons += 1
            for field in NARRATIVE_FIELDS:
                if getattr(lesson, field) in (None, "") and section[field]:
                    setattr(lesson, field, section[field])
                    filled_fields += 1

            reference = f"Source lesson {source_number:02d}: {section['heading']}"
            existing = session.scalar(
                select(Evidence.id).where(
                    Evidence.lesson_id == lesson.id,
                    Evidence.file_path == str(document_path),
                    Evidence.reference == reference,
                )
            )
            if existing is None:
                session.add(
                    Evidence(
                        lesson_id=lesson.id,
                        type="document",
                        title=DOCUMENT_TITLE,
                        reference=reference,
                        description=section["excerpt"],
                        commit_sha=commit_sha(section["source_reference"]),
                        file_path=str(document_path),
                    )
                )
                attached_evidence += 1
        session.commit()
    database.dispose()
    return matched_lessons, filled_fields, attached_evidence


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Pass the absolute path to the source .docx file.")
    path = Path(sys.argv[1]).resolve()
    if not path.is_file():
        raise SystemExit(f"Document not found: {path}")
    matched, filled, evidence = import_document(path)
    print(f"Matched {matched} lessons; filled {filled} empty fields; attached {evidence} evidence records.")
