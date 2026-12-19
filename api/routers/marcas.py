from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.core.config import settings
from api.core.database import get_db
from api.core.pagination import paginate_scalars
from api.core.rate_limit import limiter
from api.models.veiculo import Marca, Modelo
from api.schemas.veiculo import MarcaResumida, ModeloResumido

router = APIRouter()


@router.get(
    "",
    response_model=list[MarcaResumida],
    summary="Listar marcas",
    description=(
        "Retorna marcas cadastradas. Filtros: q. Paginação: pagina/limite; "
        "metadados nos headers X-Total-Count, X-Page, X-Page-Limit e X-Total-Pages."
    ),
)
@limiter.limit(settings.RATE_LIMIT_DEFAULT)
def listar_marcas(
    request: Request,
    response: Response,
    q: str | None = Query(None, description="Filtrar por nome (parcial, case-insensitive)"),
    limite: int = Query(100, ge=1, le=200, description="Itens por página"),
    pagina: int = Query(1, ge=1, description="Número da página"),
    db: Session = Depends(get_db),
):
    stmt = select(Marca).order_by(Marca.nome)
    if q:
        stmt = stmt.where(Marca.nome.ilike(f"%{q}%"))
    return paginate_scalars(db, stmt, pagina=pagina, limite=limite, response=response)


@router.get(
    "/{marca_id}",
    response_model=MarcaResumida,
    summary="Detalhe de uma marca",
)
@limiter.limit(settings.RATE_LIMIT_DEFAULT)
def detalhe_marca(
    marca_id: int,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    marca = db.get(Marca, marca_id)
    if not marca:
        raise HTTPException(status_code=404, detail="Marca não encontrada.")
    return marca


@router.get(
    "/{marca_id}/modelos",
    response_model=list[ModeloResumido],
    summary="Modelos de uma marca",
    description="Retorna os modelos de uma marca. Suporta q, pagina e limite.",
)
@limiter.limit(settings.RATE_LIMIT_DEFAULT)
def modelos_da_marca(
    marca_id: int,
    request: Request,
    response: Response,
    q: str | None = Query(None, description="Filtrar por nome do modelo"),
    limite: int = Query(100, ge=1, le=200),
    pagina: int = Query(1, ge=1),
    db: Session = Depends(get_db),
):
    if not db.get(Marca, marca_id):
        raise HTTPException(status_code=404, detail="Marca não encontrada.")

    stmt = select(Modelo).where(Modelo.marca_id == marca_id).order_by(Modelo.nome)
    if q:
        stmt = stmt.where(Modelo.nome.ilike(f"%{q}%"))
    return paginate_scalars(db, stmt, pagina=pagina, limite=limite, response=response)
