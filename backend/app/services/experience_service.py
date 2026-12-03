import re, unicodedata
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload
from app.errors import ConflictError, NotFoundError
from app.models.experience import Experience, ExperienceEvidence, ExperienceLessonLink
from app.models.experience_content import ExperiencePackage
from app.models.lesson import Lesson
from app.schemas.experience import ExperienceCreate, ExperienceDetail, ExperienceEvidenceCreate, ExperienceEvidenceRead, ExperienceLessonLinkCreate, ExperienceLessonLinkRead, ExperienceRead, ExperienceUpdate
from app.schemas.experience_content import ExperienceLibraryItem, ExperiencePackageSummary, ExperiencePublicationRead

class ExperienceService:
    def __init__(self, session: Session): self.session = session
    def list(self, q=None, project=None, category=None, status=None):
        filters=[]
        if q:
            p=f"%{q.strip()}%"; filters.append(or_(Experience.title.ilike(p), Experience.summary.ilike(p)))
        for field, value in ((Experience.project, project),(Experience.category, category),(Experience.status, status)):
            if value: filters.append(field == value)
        return [ExperienceRead.model_validate(x) for x in self.session.scalars(select(Experience).where(*filters).order_by(Experience.created_at.asc(), Experience.id.asc())).all()]
    def library(self, q=None, project=None, category=None, status=None, package_status=None):
        experiences = self.list(q, project, category, status)
        if not experiences:
            return []
        ids = [item.id for item in experiences]
        packages = self.session.scalars(
            select(ExperiencePackage)
            .where(ExperiencePackage.experience_id.in_(ids))
            .options(selectinload(ExperiencePackage.publications))
            .order_by(ExperiencePackage.created_at.desc(), ExperiencePackage.id.desc())
        ).all()
        by_experience: dict[int, list[ExperiencePackage]] = {}
        for package in packages:
            by_experience.setdefault(package.experience_id, []).append(package)
        result = []
        for experience in experiences:
            summaries = [
                ExperiencePackageSummary(
                    id=package.id,
                    format=package.format,
                    status=package.status,
                    approved_at=package.approved_at,
                    published_at=package.published_at,
                    publications=[ExperiencePublicationRead(id=pub.id, platform=pub.platform, url=pub.url, published_at=pub.published_at) for pub in package.publications],
                )
                for package in by_experience.get(experience.id, [])
            ]
            if package_status and not any(package.status == package_status for package in summaries):
                continue
            result.append(ExperienceLibraryItem(**experience.model_dump(), packages=summaries))
        return result
    def get(self, experience_id):
        value=self.session.scalar(select(Experience).where(Experience.id==experience_id).options(selectinload(Experience.evidence),selectinload(Experience.lesson_links)))
        if not value: raise NotFoundError(f"Experience {experience_id} does not exist")
        return value
    def detail(self, experience_id):
        value=self.get(experience_id); data=ExperienceRead.model_validate(value).model_dump()
        return ExperienceDetail(**data,evidence=[ExperienceEvidenceRead.model_validate(x) for x in value.evidence],lesson_links=[ExperienceLessonLinkRead.model_validate(x) for x in value.lesson_links])
    def create(self, value: ExperienceCreate):
        key=value.key or self.next_key(value.title)
        if self.session.scalar(select(Experience.id).where(Experience.key==key)): raise ConflictError(f"Experience key '{key}' already exists")
        item=Experience(**value.model_dump(exclude={'key'}),key=key); self.session.add(item); self.session.commit(); self.session.refresh(item); return ExperienceRead.model_validate(item)
    def update(self, experience_id, value: ExperienceUpdate):
        item=self.get(experience_id)
        for k,v in value.model_dump(exclude_unset=True).items(): setattr(item,k,v)
        self.session.commit(); self.session.refresh(item); return ExperienceRead.model_validate(item)
    def set_archived(self, experience_id, archived: bool):
        item=self.get(experience_id); item.status="archived" if archived else "draft"; self.session.commit(); self.session.refresh(item); return ExperienceRead.model_validate(item)
    def add_evidence(self, experience_id, value: ExperienceEvidenceCreate):
        self.get(experience_id); item=ExperienceEvidence(experience_id=experience_id,**value.model_dump()); self.session.add(item); self.session.commit(); self.session.refresh(item); return ExperienceEvidenceRead.model_validate(item)
    def add_lesson_link(self, experience_id, value: ExperienceLessonLinkCreate):
        self.get(experience_id)
        if not self.session.get(Lesson,value.lesson_id): raise NotFoundError(f"Lesson {value.lesson_id} does not exist")
        if self.session.scalar(select(ExperienceLessonLink).where(ExperienceLessonLink.experience_id==experience_id,ExperienceLessonLink.lesson_id==value.lesson_id)): raise ConflictError("That Lesson is already linked to this Experience")
        item=ExperienceLessonLink(experience_id=experience_id,**value.model_dump()); self.session.add(item); self.session.commit(); self.session.refresh(item); return ExperienceLessonLinkRead.model_validate(item)
    def delete_evidence(self, experience_id, evidence_id):
        item=self.session.scalar(select(ExperienceEvidence).where(ExperienceEvidence.id==evidence_id,ExperienceEvidence.experience_id==experience_id))
        if not item: raise NotFoundError(f"Evidence {evidence_id} does not exist for Experience {experience_id}")
        self.session.delete(item); self.session.commit()
    def delete_lesson_link(self, experience_id, link_id):
        item=self.session.scalar(select(ExperienceLessonLink).where(ExperienceLessonLink.id==link_id,ExperienceLessonLink.experience_id==experience_id))
        if not item: raise NotFoundError(f"Lesson link {link_id} does not exist for Experience {experience_id}")
        self.session.delete(item); self.session.commit()
    def next_key(self,title):
        base=re.sub(r"[^a-z0-9]+","-",unicodedata.normalize("NFKD",title).encode("ascii","ignore").decode().lower()).strip("-") or "experience"; candidate=base[:150]; n=2
        while self.session.scalar(select(Experience.id).where(Experience.key==candidate)): candidate=f"{base[:160-len(str(n))-1]}-{n}"; n+=1
        return candidate
