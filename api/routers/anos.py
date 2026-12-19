from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.core.config import settings
from api.core.database import get_db
from api.core.pagination import paginate_scalars
from api.core.rate_limit import limiter
from api.models.veiculo import ModeloAno, Versao
from api.schemas.veiculo import AnoResumido, VersaoResumida

router = APIRouter()


@router.get(
    "/{ano_id}",
    response_model=AnoResumido,
    summary="Detalhe de um ano",
)
@limiter.limit(settings.RATE_LIMIT_DEFAULT)
def detalhe_ano(
    ano_id: int,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    ano = db.get(ModeloAno, ano_id)
    if not ano:
        raise HTTPException(status_code=404, detail="Ano não encontrado.")
    return ano


@router.get(
    "/{ano_id}/versoes",
    response_model=list[VersaoResumida],
    summary="Versões de um modelo/ano",
    description="Retorna versões disponíveis para o ano informado. Suporta paginação.",
)
@limiter.limit(settings.RATE_LIMIT_DEFAULT)
def versoes_do_ano(
    ano_id: int,
    request: Request,
    response: Response,
    limite: int = Query(100, ge=1, le=200),
    pagina: int = Query(1, ge=1),
    db: Session = Depends(get_db),
):
    if not db.get(ModeloAno, ano_id):
        raise HTTPException(status_code=404, detail="Ano não encontrado.")

    stmt = (
        select(Versao)
        .where(Versao.modelo_ano_id == ano_id)
        .order_by(Versao.versao)
    )
    return paginate_scalars(db, stmt, pagina=pagina, limite=limite, response=response)
