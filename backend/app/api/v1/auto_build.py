from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.rate_limit import rate_limit
from app.db.session import get_db
from app.schemas.auto import AutoBuildIn, AutoBuildOut
from app.services.auto_build import AutoBuildService

router = APIRouter(prefix="/auto-build", tags=["auto-build"])


@router.post("/generate", response_model=AutoBuildOut, dependencies=[Depends(rate_limit("auto", 30))])
def generate(data: AutoBuildIn, db: Annotated[Session, Depends(get_db)]):
    return AutoBuildService(db).generate(data)
