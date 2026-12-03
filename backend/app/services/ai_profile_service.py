from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.registry import ProviderRegistry
from app.errors import NotFoundError
from app.models.ai import AIProfile
from app.schemas.ai import AIProfileRead, AIProfileUpdate


class AIProfileService:
    def __init__(self, session: Session, registry: ProviderRegistry) -> None:
        self.session = session
        self.registry = registry

    def list(self) -> list[AIProfileRead]:
        profiles = self.session.scalars(
            select(AIProfile).order_by(AIProfile.task_type)
        ).all()
        return [AIProfileRead.model_validate(profile) for profile in profiles]

    def get(self, task_type: str) -> AIProfile:
        profile = self.session.get(AIProfile, task_type)
        if profile is None:
            raise NotFoundError(
                f"AI profile '{task_type}' is missing; run the seed command"
            )
        return profile

    def update(self, task_type: str, value: AIProfileUpdate) -> AIProfileRead:
        profile = self.get(task_type)
        self.registry.get(value.provider)
        for field, field_value in value.model_dump().items():
            setattr(profile, field, field_value)
        self.session.commit()
        self.session.refresh(profile)
        return AIProfileRead.model_validate(profile)
