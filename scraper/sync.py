"""Incremental and conservative synchronization for vehicle data."""

import logging
import os
import sys
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

sys.path.insert(0, ".")

from api.core.config import settings
from api.core.database import SessionLocal
from api.models.scrape_erro import ScrapeErro
from api.models.veiculo import (
    Marca,
    Modelo,
    ModeloAno,
    Versao,
    VersaoDetalhe,
    VersaoDetalheHistorico,
)
from scraper.erros import registrar_erro, resolver_erro_se_existir
from scraper.sources.fichacompleta import FichaCompletaScraper

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

SOURCE_NAME = "fichacompleta"
DETAIL_FIELDS = (
    "combustivel", "tanque_litros", "consumo_cidade_alcool",
    "consumo_cidade_gasolina", "consumo_estrada_alcool",
    "consumo_estrada_gasolina", "cilindrada_cm3", "cilindros",
    "velocidade_max_kmh", "zero_a_cem_segundos", "comprimento_mm",
    "largura_mm", "altura_mm", "entre_eixos_mm", "peso_kg",
    "porta_malas_litros", "cambio", "tracao", "suspensao_dianteira",
    "suspensao_traseira", "freio_dianteiro", "freio_traseiro",
)


@dataclass
class SyncStats:
    marcas: int = 0
    modelos: int = 0
    versoes_encontradas: int = 0
    inseridas: int = 0
    atualizadas: int = 0
    inalteradas_apos_verificacao: int = 0
    ignoradas_por_periodicidade: int = 0
    adiadas_por_limite: int = 0
    falhas: int = 0
    source_policy_blocked: bool = False
    erros_pendentes: int = 0
    duracao_segundos: float = 0.0


def _now() -> datetime:
    return datetime.now(UTC)


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def upsert_marca(db: Session, nome: str) -> tuple[Marca, bool]:
    formatted = nome.strip().title()
    marca = (
        db.query(Marca)
        .filter(func.lower(Marca.nome) == func.lower(formatted))
        .first()
    )
    if marca:
        return marca, False

    marca = Marca(nome=formatted)
    db.add(marca)
    db.flush()
    return marca, True


def upsert_modelo(db: Session, marca_id: int, nome: str, url: str) -> tuple[Modelo, bool]:
    formatted = nome.strip().title()
    modelo = (
        db.query(Modelo)
        .filter(
            Modelo.marca_id == marca_id,
            func.lower(Modelo.nome) == func.lower(formatted),
        )
        .first()
    )
    if modelo:
        if modelo.url != url:
            modelo.url = url
        return modelo, False

    modelo = Modelo(marca_id=marca_id, nome=formatted, url=url)
    db.add(modelo)
    db.flush()
    return modelo, True


def upsert_ano(db: Session, modelo_id: int, ano: int) -> ModeloAno:
    record = db.query(ModeloAno).filter_by(modelo_id=modelo_id, ano=ano).first()
    if record is None:
        record = ModeloAno(modelo_id=modelo_id, ano=ano)
        db.add(record)
        db.flush()
    return record


def _format_version_name(modelo: Modelo, raw_name: str) -> str:
    name = raw_name.strip()
    if name.casefold().startswith(modelo.nome.casefold()):
        return name
    return f"{modelo.nome} {name}"


def _find_existing_version(
    db: Session, year: ModeloAno, raw_name: str, formatted_name: str, url: str
) -> Versao | None:
    return (
        db.query(Versao)
        .filter(
            Versao.modelo_ano_id == year.id,
            or_(
                Versao.url == url,
                func.lower(Versao.versao) == func.lower(formatted_name),
                func.lower(Versao.versao) == func.lower(raw_name),
            ),
        )
        .first()
    )


def _is_due_for_refresh(version: Versao, now: datetime, refresh_days: int) -> bool:
    checked_at = _aware(version.ultima_verificacao_em)
    if version.detalhe is None or checked_at is None:
        return True
    return checked_at <= now - timedelta(days=refresh_days)


def _validated_details(raw_details: dict) -> dict:
    if not isinstance(raw_details, dict):
        raise ValueError("The scraper did not return a detail dictionary.")

    details = {field: raw_details.get(field) for field in DETAIL_FIELDS}
    populated = [
        value for value in details.values()
        if value is not None and not (isinstance(value, str) and not value.strip())
    ]
    if not populated:
        raise ValueError("The technical sheet contains no recognized non-empty values.")

    for field, value in details.items():
        if isinstance(value, str) and not value.strip():
            details[field] = None

    return details


def _detail_snapshot(detail: VersaoDetalhe) -> dict:
    return {field: getattr(detail, field) for field in DETAIL_FIELDS}


def _update_existing_detail(
    db: Session, version: Versao, scraped_details: dict, source_url: str
) -> bool:
    detail = version.detalhe
    if detail is None:
        db.add(VersaoDetalhe(versao_id=version.id, **scraped_details))
        return True

    before = _detail_snapshot(detail)
    # Missing source values never erase previously stored values.
    after = {
        field: scraped_details[field] if scraped_details[field] is not None else before[field]
        for field in DETAIL_FIELDS
    }
    changed = any(before[field] != after[field] for field in DETAIL_FIELDS)

    if changed:
        db.add(
            VersaoDetalheHistorico(
                versao_id=version.id,
                fonte=SOURCE_NAME,
                fonte_url=source_url,
                dados_anteriores=before,
                dados_novos=after,
            )
        )
        for field, value in after.items():
            setattr(detail, field, value)

    return changed


def _processar_versao(
    db: Session,
    scraper: FichaCompletaScraper,
    marca: Marca,
    modelo: Modelo,
    versao_raw: dict,
    *,
    now: datetime | None = None,
) -> str:
    """Insert a new version or safely refresh an existing technical sheet."""
    now = now or _now()
    raw_name = str(versao_raw.get("versao") or "").strip()
    source_url = str(versao_raw.get("url") or "").strip()
    year_value = versao_raw.get("ano")

    if not raw_name or not source_url or not isinstance(year_value, int):
        raise ValueError(f"Invalid version listing received: {versao_raw!r}")

    formatted_name = _format_version_name(modelo, raw_name)
    context = f"{marca.nome} > {modelo.nome} > {year_value} > {formatted_name}"

    try:
        with db.begin_nested():
            year = upsert_ano(db, modelo.id, year_value)
            existing = _find_existing_version(
                db, year, raw_name, formatted_name, source_url
            )
            scraped_details = _validated_details(scraper.detalhe_versao(source_url))

            if existing is None:
                version = Versao(
                    modelo_ano_id=year.id,
                    versao=formatted_name,
                    url=source_url,
                    fonte=SOURCE_NAME,
                    fonte_url=source_url,
                    ultima_verificacao_em=now,
                )
                db.add(version)
                db.flush()
                db.add(VersaoDetalhe(versao_id=version.id, **scraped_details))
                result = "INSERIDA"
            else:
                url_changed = existing.url != source_url
                if url_changed:
                    conflicting = (
                        db.query(Versao)
                        .filter(Versao.url == source_url, Versao.id != existing.id)
                        .first()
                    )
                    if conflicting:
                        raise ValueError(
                            f"Source URL is already assigned to another version: {source_url}"
                        )
                    existing.url = source_url

                fields_changed = _update_existing_detail(
                    db, existing, scraped_details, source_url
                )
                existing.fonte = SOURCE_NAME
                existing.fonte_url = source_url
                existing.ultima_verificacao_em = now
                name_changed = existing.versao != formatted_name
                if name_changed:
                    existing.versao = formatted_name

                result = (
                    "ATUALIZADA"
                    if fields_changed or url_changed or name_changed
                    else "INALTERADA"
                )

            resolver_erro_se_existir(db, source_url)
            db.flush()

        logger.info("%s: %s", result, context)
        return result

    except Exception as exc:
        registrar_erro(
            db,
            url=source_url,
            etapa="detalhe_versao",
            exc=exc,
            contexto=context,
        )
        return "FALHA"


def _write_github_summary(stats: SyncStats) -> None:
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not summary_path:
        return

    result = (
        "## Veículo Dados BR — scraper summary\n\n"
        "| Metric | Result |\n|---|---:|\n"
        f"| Brands discovered | {stats.marcas} |\n"
        f"| Models discovered | {stats.modelos} |\n"
        f"| Versions discovered | {stats.versoes_encontradas} |\n"
        f"| New versions | {stats.inseridas} |\n"
        f"| Updated technical sheets | {stats.atualizadas} |\n"
        f"| Verified without changes | {stats.inalteradas_apos_verificacao} |\n"
        f"| Skipped by refresh interval | {stats.ignoradas_por_periodicidade} |\n"
        f"| Deferred by per-run limit | {stats.adiadas_por_limite} |\n"
        f"| Failed items | {stats.falhas} |\n"
        f"| Source policy gate | {'blocked' if stats.source_policy_blocked else 'approved'} |\n"
        f"| Pending scrape errors | {stats.erros_pendentes} |\n"
        f"| Duration (seconds) | {stats.duracao_segundos:.1f} |\n\n"
    )
    with Path(summary_path).open("a", encoding="utf-8") as summary:
        summary.write(result)


def sync() -> SyncStats:
    """Run one sync, refreshing a bounded number of stale records per execution."""
    started = _now()
    stats = SyncStats()

    if not settings.FICHACOMPLETA_SCRAPER_APPROVED:
        stats.source_policy_blocked = True
        stats.duracao_segundos = (_now() - started).total_seconds()
        logger.warning(
            "Scraping is disabled: set FICHACOMPLETA_SCRAPER_APPROVED=true only "
            "after recording source permission and usage limits."
        )
        _write_github_summary(stats)
        return stats

    db: Session = SessionLocal()

    refresh_days = max(1, settings.DETAIL_REFRESH_DAYS)
    refresh_limit = max(0, settings.MAX_EXISTING_REFRESH_PER_RUN)
    refreshed_existing = 0

    try:
        with FichaCompletaScraper(delay=settings.SCRAPER_REQUEST_DELAY) as scraper:
            # A failure or empty result here is critical; do not report a healthy run.
            marcas = scraper.listar_marcas()
            if not marcas:
                raise RuntimeError("The source returned no brands; refusing an empty sync.")
            stats.marcas = len(marcas)
            logger.info("Brands found: %d", stats.marcas)

            for marca_raw in marcas:
                marca, is_new_brand = upsert_marca(db, marca_raw["nome"])
                if is_new_brand:
                    logger.info("New brand: %s", marca.nome)

                try:
                    modelos = scraper.listar_modelos(marca_raw["url"])
                    resolver_erro_se_existir(db, marca_raw["url"])
                except Exception as exc:
                    registrar_erro(
                        db,
                        url=marca_raw["url"],
                        etapa="listar_modelos",
                        exc=exc,
                        contexto=marca.nome,
                    )
                    stats.falhas += 1
                    db.commit()
                    continue

                stats.modelos += len(modelos)

                for modelo_raw in modelos:
                    modelo, is_new_model = upsert_modelo(
                        db, marca.id, modelo_raw["nome"], modelo_raw["url"]
                    )
                    if is_new_model:
                        logger.info("New model: %s > %s", marca.nome, modelo.nome)

                    try:
                        versoes = scraper.listar_versoes(modelo_raw["url"])
                        resolver_erro_se_existir(db, modelo_raw["url"])
                    except Exception as exc:
                        registrar_erro(
                            db,
                            url=modelo_raw["url"],
                            etapa="listar_versoes",
                            exc=exc,
                            contexto=f"{marca.nome} > {modelo.nome}",
                        )
                        stats.falhas += 1
                        db.commit()
                        continue

                    stats.versoes_encontradas += len(versoes)
                    year_cache: dict[int, ModeloAno] = {}

                    for raw_version in versoes:
                        year_value = raw_version["ano"]
                        year = year_cache.get(year_value)
                        if year is None:
                            year = upsert_ano(db, modelo.id, year_value)
                            year_cache[year_value] = year

                        raw_name = str(raw_version.get("versao") or "").strip()
                        formatted_name = _format_version_name(modelo, raw_name)
                        existing = _find_existing_version(
                            db,
                            year,
                            raw_name,
                            formatted_name,
                            str(raw_version.get("url") or ""),
                        )

                        if existing is not None:
                            if not _is_due_for_refresh(existing, _now(), refresh_days):
                                stats.ignoradas_por_periodicidade += 1
                                continue
                            if refreshed_existing >= refresh_limit:
                                stats.adiadas_por_limite += 1
                                continue
                            refreshed_existing += 1

                        result = _processar_versao(
                            db, scraper, marca, modelo, raw_version
                        )
                        if result == "INSERIDA":
                            stats.inseridas += 1
                        elif result == "ATUALIZADA":
                            stats.atualizadas += 1
                        elif result == "INALTERADA":
                            stats.inalteradas_apos_verificacao += 1
                        elif result == "FALHA":
                            stats.falhas += 1

                    db.commit()

                db.commit()

    except Exception:
        db.rollback()
        logger.exception("Fatal scraper synchronization error.")
        raise
    finally:
        try:
            stats.erros_pendentes = db.query(ScrapeErro).count()
        except Exception:
            stats.erros_pendentes = -1
        db.close()

    stats.duracao_segundos = (_now() - started).total_seconds()
    logger.info(
        "Sync finished: %s",
        ", ".join(f"{key}={value}" for key, value in asdict(stats).items()),
    )
    _write_github_summary(stats)
    return stats


if __name__ == "__main__":
    result = sync()
    if result.falhas:
        logger.error(
            "Sync completed with %d failures. GitHub Actions will mark this run as failed.",
            result.falhas,
        )
        sys.exit(1)
