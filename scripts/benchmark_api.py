"""Reproducible PostgreSQL benchmark for the public API.

Run only against a disposable database:
    ENVIRONMENT=benchmark DATABASE_URL=postgresql+psycopg://... \
        python scripts/benchmark_api.py --rounds 10 --output benchmark-report.json

The script refuses non-test/non-benchmark environments and non-empty databases.
It seeds a deterministic synthetic catalogue, measures representative endpoints,
records SQL statement counts, tests conditional GETs, and captures PostgreSQL
EXPLAIN ANALYZE plans. It never writes to an application database with existing data.
"""

import argparse
import json
import math
import statistics
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient
from sqlalchemy import event, func, select, text
from sqlalchemy.orm import Session

from api.core.config import settings
from api.core.database import SessionLocal, engine
from api.models.veiculo import Marca, Modelo, ModeloAno, Versao, VersaoDetalhe
from main import app

BRANDS = 12
MODELS_PER_BRAND = 20
YEARS_PER_MODEL = 7
VERSIONS_PER_YEAR = 3
PAGE_LIMIT = 50


def percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    if not ordered:
        return 0.0
    index = max(0, math.ceil(fraction * len(ordered)) - 1)
    return ordered[index]


def seed_catalogue(db: Session) -> dict:
    existing = int(db.scalar(select(func.count()).select_from(Marca)) or 0)
    if existing:
        raise RuntimeError(
            "Benchmark database is not empty. Use a disposable PostgreSQL database "
            "containing only the Alembic schema."
        )

    brands = []
    for brand_index in range(BRANDS):
        brand = Marca(nome=f"Benchmark Brand {brand_index:02d}")
        for model_index in range(MODELS_PER_BRAND):
            model = Modelo(
                nome=f"Model {model_index:02d}",
                url=f"https://benchmark.invalid/brand-{brand_index}/model-{model_index}",
            )
            brand.modelos.append(model)
            for year_index in range(YEARS_PER_MODEL):
                year = ModeloAno(ano=2018 + year_index)
                model.anos.append(year)
                for version_index in range(VERSIONS_PER_YEAR):
                    version = Versao(
                        versao=f"Version {version_index:02d}",
                        url=(
                            "https://benchmark.invalid/"
                            f"{brand_index}/{model_index}/{year_index}/{version_index}"
                        ),
                        fonte="benchmark",
                        fonte_url="https://benchmark.invalid/source",
                    )
                    version.detalhe = VersaoDetalhe(
                        combustivel="Flex",
                        tanque_litros=48.0,
                        consumo_cidade_gasolina=12.0 + version_index,
                        consumo_estrada_gasolina=14.0 + version_index,
                        cilindrada_cm3=999 + version_index,
                        cilindros="3 em linha",
                        peso_kg=980 + version_index,
                    )
                    year.versoes.append(version)
        brands.append(brand)

    db.add_all(brands)
    db.flush()

    first_brand = db.scalar(
        select(Marca).where(Marca.nome == "Benchmark Brand 00")
    )
    first_model = db.scalar(
        select(Modelo).where(
            Modelo.marca_id == first_brand.id,
            Modelo.nome == "Model 00",
        )
    )
    first_year = db.scalar(
        select(ModeloAno).where(
            Modelo.modelo_id == first_model.id,
            Modelo.ano == 2018,
        )
    )
    first_version = db.scalar(
        select(Versao).where(Versao.modelo_ano_id == first_year.id)
    )
    db.commit()

    return {
        "brands": BRANDS,
        "models": BRANDS * MODELS_PER_BRAND,
        "years": BRANDS * MODELS_PER_BRAND * YEARS_PER_MODEL,
        "versions": (
            BRANDS
            * MODELS_PER_BRAND
            * YEARS_PER_MODEL
            * VERSIONS_PER_YEAR
        ),
        "brand_id": first_brand.id,
        "model_id": first_model.id,
        "year": first_year.ano,
        "version_id": first_version.id,
    }


def explain_postgresql(db: Session, sample: dict) -> dict:
    if engine.dialect.name != "postgresql":
        return {"status": "skipped", "reason": "EXPLAIN report requires PostgreSQL."}

    plans = {
        "brands_page": (
            "SELECT id, nome FROM marcas ORDER BY nome LIMIT 50 OFFSET 0",
            {},
        ),
        "models_by_brand": (
            "SELECT id, nome, url, marca_id FROM modelos "
            "WHERE marca_id = :brand_id ORDER BY nome LIMIT 50 OFFSET 0",
            {"brand_id": sample["brand_id"]},
        ),
        "years_by_model": (
            "SELECT id, ano, modelo_id FROM modelos_anos "
            "WHERE modelo_id = :model_id ORDER BY ano DESC LIMIT 50 OFFSET 0",
            {"model_id": sample["model_id"]},
        ),
        "versions_by_model_and_year": (
            "SELECT v.id, v.versao, v.url FROM versoes AS v "
            "JOIN modelos_anos AS ma ON ma.id = v.modelo_ano_id "
            "WHERE ma.modelo_id = :model_id AND ma.ano = :year "
            "ORDER BY v.versao LIMIT 50 OFFSET 0",
            {"model_id": sample["model_id"], "year": sample["year"]},
        ),
    }

    results = {}
    for name, (statement, params) in plans.items():
        payload = db.execute(
            text(f"EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) {statement}"),
            params,
        ).scalar_one()
        root = payload[0]["Plan"]
        results[name] = {
            "root_node": root.get("Node Type"),
            "actual_rows": root.get("Actual Rows"),
            "actual_total_time_ms": root.get("Actual Total Time"),
            "shared_hit_blocks": root.get("Shared Hit Blocks"),
            "shared_read_blocks": root.get("Shared Read Blocks"),
            "plan": payload,
        }
    return {"status": "ok", "queries": results}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rounds", type=int, default=10)
    parser.add_argument("--output", default="benchmark-report.json")
    args = parser.parse_args()

    if settings.ENVIRONMENT not in {"test", "benchmark"}:
        raise SystemExit(
            "Refusing to benchmark unless ENVIRONMENT is 'test' or 'benchmark'."
        )
    if args.rounds < 3 or args.rounds > 100:
        raise SystemExit("--rounds must be between 3 and 100.")
    if engine.dialect.name != "postgresql":
        raise SystemExit("Use a disposable PostgreSQL database for this benchmark.")

    db = SessionLocal()
    try:
        sample = seed_catalogue(db)
        urls = {
            "brands_page": f"/api/v1/marcas?pagina=1&limite={PAGE_LIMIT}",
            "models_by_brand": (
                f"/api/v1/marcas/{sample['brand_id']}/modelos"
                f"?pagina=1&limite={PAGE_LIMIT}"
            ),
            "years_by_model": (
                f"/api/v1/modelos/{sample['model_id']}/anos"
                f"?pagina=1&limite={PAGE_LIMIT}"
            ),
            "versions_by_model_and_year": (
                f"/api/v1/versoes?modelo_id={sample['model_id']}"
                f"&ano={sample['year']}&pagina=1&limite={PAGE_LIMIT}"
            ),
            "version_detail": f"/api/v1/versoes/{sample['version_id']}",
        }

        query_count = 0

        def count_query(*_args, **_kwargs):
            nonlocal query_count
            query_count += 1

        event.listen(engine, "before_cursor_execute", count_query)
        measurements = {}
        try:
            with TestClient(app) as client:
                for name, url in urls.items():
                    client.get(url)  # Warm-up.
                    durations = []
                    counts = []
                    final_response = None

                    for _ in range(args.rounds):
                        query_count = 0
                        started = time.perf_counter()
                        final_response = client.get(url)
                        durations.append((time.perf_counter() - started) * 1000)
                        counts.append(query_count)

                        if final_response.status_code != 200:
                            raise RuntimeError(
                                f"{name} returned HTTP {final_response.status_code}"
                            )

                    query_count = 0
                    conditional = client.get(
                        url,
                        headers={"If-None-Match": final_response.headers["etag"]},
                    )
                    conditional_queries = query_count
                    if conditional.status_code != 304:
                        raise RuntimeError(
                            f"{name} did not validate If-None-Match "
                            f"(HTTP {conditional.status_code})"
                        )

                    measurements[name] = {
                        "http_status": final_response.status_code,
                        "rounds": args.rounds,
                        "latency_ms": {
                            "median": round(statistics.median(durations), 3),
                            "p95": round(percentile(durations, 0.95), 3),
                            "max": round(max(durations), 3),
                        },
                        "sql_statements_per_request": {
                            "median": statistics.median(counts),
                            "max": max(counts),
                        },
                        "conditional_get": {
                            "status": conditional.status_code,
                            "sql_statements": conditional_queries,
                            "bytes_saved": len(final_response.content),
                        },
                    }
        finally:
            event.remove(engine, "before_cursor_execute", count_query)

        plans = explain_postgresql(db, sample)
        report = {
            "generated_at": datetime.now(UTC).isoformat(),
            "environment": settings.ENVIRONMENT,
            "database": engine.dialect.name,
            "dataset": {
                key: value
                for key, value in sample.items()
                if key.endswith("s") and key != "year"
            },
            "policy": {
                "http_cache_max_age_seconds": settings.HTTP_CACHE_MAX_AGE_SECONDS,
                "measurement_note": (
                    "CI latency is a reproducible reference, not a production SLO. "
                    "Repeat against a production-sized staging dataset before adding "
                    "indexes or server-side caching."
                ),
            },
            "endpoints": measurements,
            "query_plans": plans,
        }

        output = Path(args.output)
        output.write_text(
            json.dumps(report, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(json.dumps(report, ensure_ascii=False, indent=2))
        print(f"Benchmark report written to {output.resolve()}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
