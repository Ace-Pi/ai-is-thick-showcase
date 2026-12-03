import sys
from pathlib import Path
from xml.sax.saxutils import escape
from zipfile import ZipFile

import pytest
from httpx2 import ASGITransport, AsyncClient
from sqlalchemy import func, select
from app.models import Experience, ExperienceEvidence, Lesson
from app.config import PROJECT_ROOT

sys.path.insert(0, str(PROJECT_ROOT / "backend" / "scripts"))
from import_experience_document import import_document


@pytest.mark.anyio
async def test_experience_story_evidence_links_and_archive(test_app):
    async with AsyncClient(transport=ASGITransport(app=test_app), base_url="http://test") as client:
        lesson = (await client.post("/api/v1/lessons", json={"title":"General principle","summary":"Original summary","category":"testing"})).json()
        first = await client.post("/api/v1/experiences", json={"title":"My experiment"})
        assert first.status_code == 201
        item = first.json(); base = f"/api/v1/experiences/{item['id']}"
        second = (await client.post("/api/v1/experiences", json={"title":"My experiment"})).json()
        assert second["key"] != item["key"]
        assert (await client.patch(base, json={"what_i_tried":"A smaller task"})).json()["what_i_tried"] == "A smaller task"
        assert (await client.patch(base, json={"title":None})).status_code == 422
        assert (await client.patch(base, json={"key":"changed"})).status_code == 422
        evidence = await client.post(base+"/evidence", json={"type":"manual_note","title":"My observation","description":"Recorded by me"})
        assert evidence.status_code == 201
        link = await client.post(base+"/lesson-links", json={"lesson_id":lesson["id"],"relationship_type":"supports"})
        assert link.status_code == 201
        assert (await client.post(base+"/lesson-links", json={"lesson_id":lesson["id"],"relationship_type":"supports"})).status_code == 409
        detail = (await client.get(base)).json()
        assert len(detail["evidence"]) == len(detail["lesson_links"]) == 1
        assert (await client.delete(f"/api/v1/experiences/{second['id']}/evidence/{evidence.json()['id']}")).status_code == 404
        assert (await client.delete(base+f"/evidence/{evidence.json()['id']}")).status_code == 204
        assert (await client.delete(base+f"/lesson-links/{link.json()['id']}")).status_code == 204
        assert (await client.post(base+"/archive")).json()["status"] == "archived"
        assert (await client.post(base+"/restore")).json()["status"] == "draft"
        assert (await client.get(f"/api/v1/lessons/{lesson['id']}")).json()["summary"] == "Original summary"


def test_docx_import_preserves_edits_and_general_lessons(test_app, tmp_path):
    path = tmp_path / "source.docx"
    labels = ["What I was trying to do", "What went wrong", "What I tried", "What fixed it", "Why the fix worked", "What I learned", "Where I used it"]
    paragraphs=[]
    for number in range(1,31):
        paragraphs += [f"{number:02d}. AI Is Thick. Test incident {number}", "Commit abcdef1 - Source reference"]
        for label in labels: paragraphs += [label, f"Document account for {label}"]
    xml='<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'+''.join(f'<w:p><w:r><w:t>{escape(p)}</w:t></w:r></w:p>' for p in paragraphs)+'</w:body></w:document>'
    with ZipFile(path,"w") as archive: archive.writestr("word/document.xml",xml)
    url=str(test_app.state.db.engine.url)
    with test_app.state.db.session() as session:
        session.add(Lesson(key="existing-lesson", title="Existing lesson", summary="Preserve this summary", category="testing"))
        session.commit()
    assert import_document(path,url) == (30,30)
    with test_app.state.db.session() as session:
        item=session.scalar(select(Experience).where(Experience.key=="demo-01")); item.what_i_tried="User edit"; session.commit()
    assert import_document(path,url) == (0,0)
    with test_app.state.db.session() as session:
        assert session.scalar(select(func.count(Experience.id))) == 30
        assert session.scalar(select(func.count(ExperienceEvidence.id))) == 30
        assert session.scalar(select(Experience).where(Experience.key=="demo-01")).what_i_tried == "User edit"
        assert session.scalar(select(func.count(Lesson.id))) == 1
        assert session.scalar(select(Lesson).where(Lesson.key == "existing-lesson")).summary == "Preserve this summary"
