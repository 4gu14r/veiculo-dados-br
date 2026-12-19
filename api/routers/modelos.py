from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.core.config import settings
from api.core.database import get_db
from api.core.pagination import paginate_scalars
from api.core.rate_limit import limiter
from api.models.veiculo import Modelo, ModeloAno
from api.schemas.veiculo import AnoResumido, ModeloResumido

router = APIRouter()


@router.get(
    "",
    response_model=list[ModeloResumido],
    summary="Listar modelos",
    description="Retorna modelos. Filtros: q e marca_id. Paginação por pagina/limite.",
)
@limiter.limit(settings.RATE_LIMIT_DEFAULT)
def listar_modelos(
    request: Request,
    response: Response,
    q: str | None = Query(None, description="Filtrar por nome (parcial, case-insensitive)"),
    marca_id: int | None = Query(None, description="Filtrar por ID de marca"),
    limite: int = Query(100, ge=1, le=200),
    pagina: int = Query(1, ge=1),
    db: Session = Depends(get_db),
):
    stmt = select(Modelo).order_by(Modelo.nome)
    if q:
        stmt = stmt.where(Modelo.nome.ilike(f"%{q}%"))
    if marca_id is not None:
        stmt = stmt.where(Modelo.marca_id == marca_id)
    return paginate_scalars(db, stmt, pagina=pagina, limite=limite, response=response)


@router.get(
    "/{modelo_id}",
    response_model=ModeloResumido,
    summary="Detalhe de um modelo",
)
@limiter.limit(settings.RATE_LIMIT_DEFAULT)
def detalhe_modelo(
    modelo_id: int,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    modelo = db.get(Modelo, modelo_id)
    if not modelo:
        raise HTTPException(status_code=404, detail="Modelo não encontrado.")
    return modelo


@router.get(
    "/{modelo_id}/anos",
    response_model=list[AnoResumido],
    summary="Anos disponíveis de um modelo",
    description="Retorna os anos com versões cadastradas para um modelo. Suporta paginação.",
)
@limiter.limit(settings.RATE_LIMIT_DEFAULT)
def anos_do_modelo(
    modelo_id: int,
    request: Request,
    response: Response,
    limite: int = Query(100, ge=1, le=200),
    pagina: int = Query(1, ge=1),
    db: Session = Depends(get_db),
):
    if not db.get(Modelo, modelo_id):
        raise HTTPException(status_code=404, detail="Modelo não encontrado.")

    stmt = (
        select(ModeloAno)
        .where(ModeloAno.modelo_id == modelo_id)
        .order_by(ModeloAno.ano.desc())
    )
    return paginate_scalars(db, stmt, pagina=pagina, limite=limite, response=response)
