import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Response
from sqlalchemy.orm import Session

from app.core.rate_limit import rate_limit
from app.db.session import get_db
from app.schemas.public import (
    BuildCreated,
    BuildIn,
    BuildOut,
    CandidatesIn,
    CandidateVerdict,
    CompatibilityOut,
    EvaluateIn,
    Evaluation,
)
from app.services.builds import BuildService

router = APIRouter(prefix="/builds", tags=["builds"])
DB = Annotated[Session, Depends(get_db)]
EditToken = Annotated[str | None, Header(alias="X-Edit-Token")]


@router.post("/evaluate", response_model=Evaluation, summary="Цены и совместимость без сохранения")
def evaluate(data: EvaluateIn, db: DB):
    return BuildService(db).evaluate_items(data.items, data.computers)


@router.post("/candidates", response_model=dict[uuid.UUID, CandidateVerdict],
             summary="Подойдёт ли каждый из товаров к текущей сборке")
def candidates(data: CandidatesIn, db: DB):
    return BuildService(db).evaluate_candidates(data.items, data.category, data.candidate_ids)


@router.post("", response_model=BuildCreated, status_code=201, dependencies=[Depends(rate_limit("build", 20))])
def create(data: BuildIn, db: DB):
    build, token = BuildService(db).create(data)
    return BuildCreated(id=build.id, share_token=build.share_token, edit_token=token)


@router.get("/shared/{share_token}", response_model=BuildOut)
def shared(share_token: str, db: DB):
    return BuildService(db).get_shared(share_token)


@router.get("/{build_id}", response_model=BuildOut)
def get(build_id: uuid.UUID, db: DB, token: EditToken = None):
    return BuildService(db).get_owned(build_id, token)


@router.put("/{build_id}", response_model=BuildOut)
def update(build_id: uuid.UUID, data: BuildIn, db: DB, token: EditToken = None):
    service = BuildService(db)
    service.update(build_id, token, data)
    return service.get_owned(build_id, token)


@router.delete("/{build_id}", status_code=204)
def delete(build_id: uuid.UUID, db: DB, token: EditToken = None):
    BuildService(db).delete(build_id, token)
    return Response(status_code=204)


@router.post("/{build_id}/compatibility", response_model=CompatibilityOut)
def compatibility(build_id: uuid.UUID, db: DB, token: EditToken = None):
    return BuildService(db).get_owned(build_id, token).evaluation.compatibility
