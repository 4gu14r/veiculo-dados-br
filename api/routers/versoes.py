from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from api.core.config import settings
from api.core.database import get_db
from api.core.pagination import paginate_scalars
from api.core.rate_limit import limiter
from api.models.veiculo import ModeloAno, Versao, VersaoDetalheHistorico
from api.schemas.veiculo import (
    VersaoCompleta,
    VersaoDetalheHistoricoSchema,
    VersaoResumida,
)

router = APIRouter()


@router.get(
    "",
    response_model=list[VersaoResumida],
    summary="Listar versões",
    description="Retorna versões filtradas opcionalmente por ano e/ou modelo. Suporta paginação.",
)
@limiter.limit(settings.RATE_LIMIT_DEFAULT)
def listar_versoes(
    request: Request,
    response: Response,
    ano: int | None = Query(None, description="Filtrar por ano"),
    modelo_id: int | None = Query(None, description="Filtrar por ID do modelo"),
    limite: int = Query(100, ge=1, le=200),
    pagina: int = Query(1, ge=1),
    db: Session = Depends(get_db),
):
    stmt = select(Versao).order_by(Versao.versao)
    if ano is not None or modelo_id is not None:
        stmt = stmt.join(ModeloAno, Versao.modelo_ano_id == ModeloAno.id)
        if ano is not None:
            stmt = stmt.where(ModeloAno.ano == ano)
        if modelo_id is not None:
            stmt = stmt.where(ModeloAno.modelo_id == modelo_id)
    return paginate_scalars(db, stmt, pagina=pagina, limite=limite, response=response)


@router.get(
    "/{versao_id}/historico",
    response_model=list[VersaoDetalheHistoricoSchema],
    summary="Histórico de alterações da ficha técnica",
    description="Retorna até 100 snapshots de alterações efetivas, do mais recente para o mais antigo.",
)
@limiter.limit(settings.RATE_LIMIT_DEFAULT)
def historico_versao(
    versao_id: int,
    request: Request,
    response: Response,
    limite: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
):
    version = db.get(Versao, versao_id)
    if version is None:
        raise HTTPException(status_code=404, detail="Versão não encontrada.")

    stmt = (
        select(VersaoDetalheHistorico)
        .where(VersaoDetalheHistorico.versao_id == versao_id)
        .order_by(VersaoDetalheHistorico.criado_em.desc())
        .limit(limite)
    )
    return db.scalars(stmt).all()


@router.get(
    "/{versao_id}",
    response_model=VersaoCompleta,
    summary="Ficha técnica completa de uma versão",
    description=(
        "Retorna os dados técnicos, fonte e última verificação da versão: combustível, tanque, "
        "consumo, motor, dimensões, transmissão, suspensão e freios."
    ),
)
@limiter.limit(settings.RATE_LIMIT_DEFAULT)
def detalhe_versao(
    versao_id: int,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    stmt = (
        select(Versao)
        .options(joinedload(Versao.detalhe))
        .where(Versao.id == versao_id)
    )
    version = db.scalars(stmt).first()
    if version is None:
        raise HTTPException(status_code=404, detail="Versão não encontrada.")
    return version
