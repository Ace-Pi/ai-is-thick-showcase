from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session
from app.db import get_session
from app.schemas.experience import ExperienceCreate, ExperienceDetail, ExperienceEvidenceCreate, ExperienceEvidenceRead, ExperienceLessonLinkCreate, ExperienceLessonLinkRead, ExperienceRead, ExperienceUpdate
from app.schemas.experience_content import ExperienceLibraryItem
from app.services.experience_service import ExperienceService
router=APIRouter()
@router.get('',response_model=list[ExperienceRead])
async def list_experiences(q:str|None=None,project:str|None=None,category:str|None=None,status_filter:str|None=None,session:Session=Depends(get_session)): return ExperienceService(session).list(q,project,category,status_filter)
@router.get('/library',response_model=list[ExperienceLibraryItem])
async def experience_library(q:str|None=None,project:str|None=None,category:str|None=None,status_filter:str|None=None,package_status:str|None=None,session:Session=Depends(get_session)): return ExperienceService(session).library(q,project,category,status_filter,package_status)
@router.post('',response_model=ExperienceRead,status_code=status.HTTP_201_CREATED)
async def create_experience(value:ExperienceCreate,session:Session=Depends(get_session)): return ExperienceService(session).create(value)
@router.get('/{experience_id}',response_model=ExperienceDetail)
async def get_experience(experience_id:int,session:Session=Depends(get_session)): return ExperienceService(session).detail(experience_id)
@router.patch('/{experience_id}',response_model=ExperienceRead)
async def update_experience(experience_id:int,value:ExperienceUpdate,session:Session=Depends(get_session)): return ExperienceService(session).update(experience_id,value)
@router.post('/{experience_id}/archive',response_model=ExperienceRead)
async def archive_experience(experience_id:int,session:Session=Depends(get_session)): return ExperienceService(session).set_archived(experience_id,True)
@router.post('/{experience_id}/restore',response_model=ExperienceRead)
async def restore_experience(experience_id:int,session:Session=Depends(get_session)): return ExperienceService(session).set_archived(experience_id,False)
@router.post('/{experience_id}/evidence',response_model=ExperienceEvidenceRead,status_code=status.HTTP_201_CREATED)
async def add_evidence(experience_id:int,value:ExperienceEvidenceCreate,session:Session=Depends(get_session)): return ExperienceService(session).add_evidence(experience_id,value)
@router.post('/{experience_id}/lesson-links',response_model=ExperienceLessonLinkRead,status_code=status.HTTP_201_CREATED)
async def add_lesson_link(experience_id:int,value:ExperienceLessonLinkCreate,session:Session=Depends(get_session)): return ExperienceService(session).add_lesson_link(experience_id,value)
@router.delete('/{experience_id}/evidence/{evidence_id}',status_code=status.HTTP_204_NO_CONTENT)
async def delete_evidence(experience_id:int,evidence_id:int,session:Session=Depends(get_session)): ExperienceService(session).delete_evidence(experience_id,evidence_id); return Response(status_code=status.HTTP_204_NO_CONTENT)
@router.delete('/{experience_id}/lesson-links/{link_id}',status_code=status.HTTP_204_NO_CONTENT)
async def delete_lesson_link(experience_id:int,link_id:int,session:Session=Depends(get_session)): ExperienceService(session).delete_lesson_link(experience_id,link_id); return Response(status_code=status.HTTP_204_NO_CONTENT)
