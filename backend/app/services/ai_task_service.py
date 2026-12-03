from sqlalchemy.orm import Session

from app.ai.registry import ProviderRegistry
from app.errors import NotFoundError
from app.models.source import Source
from app.schemas.ai import LessonExtractionRequest, LessonExtractionSuggestion
from app.schemas.knowledge import CandidateCreate, CandidateRead
from app.services.ai_service import AIService
from app.services.candidate_service import CandidateService


class AITaskService:
    def __init__(self, session: Session, registry: ProviderRegistry) -> None:
        self.session = session
        self.registry = registry

    async def extract_lesson(self, value: LessonExtractionRequest) -> CandidateRead:
        source_context = "No registered source was supplied."
        if value.source_id is not None:
            source = self.session.get(Source, value.source_id)
            if source is None:
                raise NotFoundError(f"Source {value.source_id} does not exist")
            source_context = (
                f"Registered source: type={source.type}; name={source.name}; "
                f"external_id={source.external_id or 'none'}."
            )

        prompt = f"""Extract one structured engineering lesson from the rough note below.

Use only facts present in the note and source context. Do not invent personal experience,
results, measurements, failures, fixes, projects, or evidence. Use null for unsupported
optional fields. The result is only a candidate for later human review.

{source_context}

ROUGH NOTE:
{value.rough_text}
"""
        suggestion = await AIService(
            self.session, self.registry
        ).generate_structured(
            task_type="lesson_extractor",
            prompt=prompt,
            output_model=LessonExtractionSuggestion,
        )
        return CandidateService(self.session).create(
            CandidateCreate(
                rough_text=value.rough_text,
                source_id=value.source_id,
                suggested_lesson_json=suggestion.model_dump(mode="json"),
            )
        )
