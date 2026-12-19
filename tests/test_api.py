"""
Testes de integração dos endpoints da API.
Cada teste usa o banco SQLite in-memory via conftest.py.
"""

from api.models.veiculo import Marca, Modelo, ModeloAno, Versao, VersaoDetalhe

# ── Helpers ────────────────────────────────────────────────────────────────────


def criar_marca(db, nome="Fiat") -> Marca:
    m = Marca(nome=nome)
    db.add(m)
    db.flush()
    return m


def criar_modelo(db, marca_id: int, nome="Uno", url="http://exemplo.com/uno") -> Modelo:
    m = Modelo(marca_id=marca_id, nome=nome, url=url)
    db.add(m)
    db.flush()
    return m


def criar_ano(db, modelo_id: int, ano=2020) -> ModeloAno:
    ma = ModeloAno(modelo_id=modelo_id, ano=ano)
    db.add(ma)
    db.flush()
    return ma


def criar_versao(
    db, modelo_ano_id: int, versao="Fire 1.0", url="http://exemplo.com/fire"
) -> Versao:
    v = Versao(modelo_ano_id=modelo_ano_id, versao=versao, url=url)
    db.add(v)
    db.flush()
    return v


def criar_detalhe(db, versao_id: int) -> VersaoDetalhe:
    d = VersaoDetalhe(
        versao_id=versao_id,
        combustivel="Gasolina",
        tanque_litros=48.0,
        consumo_cidade_gasolina=11.5,
        consumo_estrada_gasolina=14.2,
        cilindrada_cm3=999,
        velocidade_max_kmh=160,
        peso_kg=920,
    )
    db.add(d)
    db.flush()
    return d


# ── Health ─────────────────────────────────────────────────────────────────────


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


# ── Marcas ─────────────────────────────────────────────────────────────────────


def test_listar_marcas_vazio(client):
    r = client.get("/api/v1/marcas")
    assert r.status_code == 200
    assert r.json() == []


def test_listar_marcas(client, db):
    criar_marca(db, "Fiat")
    criar_marca(db, "Volkswagen")
    db.commit()
    r = client.get("/api/v1/marcas")
    assert r.status_code == 200
    nomes = [m["nome"] for m in r.json()]
    assert "Fiat" in nomes
    assert "Volkswagen" in nomes


def test_listar_marcas_filtro(client, db):
    criar_marca(db, "Fiat")
    criar_marca(db, "Ford")
    db.commit()
    r = client.get("/api/v1/marcas?q=fia")
    assert r.status_code == 200
    assert len(r.json()) == 1
    assert r.json()[0]["nome"] == "Fiat"


def test_modelos_da_marca(client, db):
    marca = criar_marca(db)
    criar_modelo(db, marca.id, "Uno")
    criar_modelo(db, marca.id, "Palio")
    db.commit()
    r = client.get(f"/api/v1/marcas/{marca.id}/modelos")
    assert r.status_code == 200
    assert len(r.json()) == 2


# ── Modelos ────────────────────────────────────────────────────────────────────


def test_listar_modelos(client, db):
    marca = criar_marca(db)
    criar_modelo(db, marca.id)
    db.commit()
    r = client.get("/api/v1/modelos")
    assert r.status_code == 200
    assert len(r.json()) == 1


def test_modelo_nao_encontrado_ao_listar_anos(client):
    r = client.get("/api/v1/modelos/9999/anos")
    assert r.status_code == 404


def test_anos_do_modelo(client, db):
    marca = criar_marca(db)
    modelo = criar_modelo(db, marca.id)
    criar_ano(db, modelo.id, 2020)
    criar_ano(db, modelo.id, 2021)
    db.commit()
    r = client.get(f"/api/v1/modelos/{modelo.id}/anos")
    assert r.status_code == 200
    anos = [a["ano"] for a in r.json()]
    assert 2020 in anos
    assert 2021 in anos


# ── Versões ────────────────────────────────────────────────────────────────────


def test_detalhe_versao_com_ficha(client, db):
    marca = criar_marca(db)
    modelo = criar_modelo(db, marca.id)
    ano = criar_ano(db, modelo.id)
    versao = criar_versao(db, ano.id)
    criar_detalhe(db, versao.id)
    db.commit()

    r = client.get(f"/api/v1/versoes/{versao.id}")
    assert r.status_code == 200
    data = r.json()
    assert data["versao"] == "Fire 1.0"
    assert data["detalhe"]["combustivel"] == "Gasolina"
    assert data["detalhe"]["tanque_litros"] == 48.0
    assert data["detalhe"]["cilindrada_cm3"] == 999


def test_versao_nao_encontrada(client):
    r = client.get("/api/v1/versoes/9999")
    assert r.status_code == 404


def test_listar_versoes_por_ano(client, db):
    marca = criar_marca(db)
    modelo = criar_modelo(db, marca.id)
    ano = criar_ano(db, modelo.id, 2019)
    criar_versao(db, ano.id, "1.0", "http://x.com/1")
    db.commit()

    r = client.get("/api/v1/versoes?ano=2019")
    assert r.status_code == 200
    assert len(r.json()) == 1


def test_listar_versoes_por_modelo_e_ano(client, db):
    """Cobre o caso que antes era resolvido por /api/v1/anos/{id}/versoes."""
    marca = criar_marca(db)
    modelo = criar_modelo(db, marca.id)
    ano_2022 = criar_ano(db, modelo.id, 2022)
    ano_2023 = criar_ano(db, modelo.id, 2023)
    criar_versao(db, ano_2022.id, "1.0 Fire Flex", "http://a.com/1")
    criar_versao(db, ano_2022.id, "1.4 Attractive", "http://a.com/2")
    criar_versao(db, ano_2023.id, "1.0 Firefly", "http://a.com/3")
    db.commit()

    r = client.get(f"/api/v1/versoes?modelo_id={modelo.id}&ano=2022")
    assert r.status_code == 200
    assert len(r.json()) == 2


def test_brand_and_model_detail_routes(client, db):
    marca = criar_marca(db)
    modelo = criar_modelo(db, marca.id)
    db.commit()

    assert client.get(f"/api/v1/marcas/{marca.id}").json()["nome"] == "Fiat"
    assert client.get(f"/api/v1/modelos/{modelo.id}").json()["nome"] == "Uno"
    assert client.get("/api/v1/marcas/9999").status_code == 404
    assert client.get("/api/v1/modelos/9999").status_code == 404


def test_year_router_is_registered(client, db):
    marca = criar_marca(db)
    modelo = criar_modelo(db, marca.id)
    year = criar_ano(db, modelo.id, 2024)
    criar_versao(db, year.id, "1.0", "https://example.test/1.0")
    db.commit()

    assert client.get(f"/api/v1/anos/{year.id}").status_code == 200
    assert len(client.get(f"/api/v1/anos/{year.id}/versoes").json()) == 1


def test_list_endpoints_publish_pagination_headers(client, db):
    criar_marca(db, "Fiat")
    criar_marca(db, "Ford")
    db.commit()

    response = client.get("/api/v1/marcas?pagina=1&limite=1")
    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.headers["x-total-count"] == "2"
    assert response.headers["x-page"] == "1"
    assert response.headers["x-page-limit"] == "1"
    assert response.headers["x-total-pages"] == "2"


def test_version_response_includes_source_metadata(client, db):
    marca = criar_marca(db)
    modelo = criar_modelo(db, marca.id)
    year = criar_ano(db, modelo.id)
    version = criar_versao(db, year.id)
    version.fonte = "fichacompleta"
    version.fonte_url = version.url
    criar_detalhe(db, version.id)
    db.commit()

    response = client.get(f"/api/v1/versoes/{version.id}")
    assert response.status_code == 200
    assert response.json()["fonte"] == "fichacompleta"
    assert response.json()["fonte_url"] == version.url


def test_public_api_gets_include_etag_and_cache_policy(client, db):
    criar_marca(db, "Fiat")
    db.commit()

    response = client.get("/api/v1/marcas")
    assert response.status_code == 200
    assert response.headers["etag"].startswith('"')
    assert response.headers["cache-control"] == "public, max-age=60, must-revalidate"


def test_if_none_match_returns_304_without_a_body(client, db):
    criar_marca(db, "Fiat")
    db.commit()

    first = client.get("/api/v1/marcas")
    second = client.get(
        "/api/v1/marcas",
        headers={"If-None-Match": first.headers["etag"]},
    )

    assert second.status_code == 304
    assert second.content == b""
    assert second.headers["etag"] == first.headers["etag"]


def test_etag_changes_when_the_representation_changes(client, db):
    criar_marca(db, "Fiat")
    db.commit()
    first = client.get("/api/v1/marcas")

    criar_marca(db, "Ford")
    db.commit()
    second = client.get(
        "/api/v1/marcas",
        headers={"If-None-Match": first.headers["etag"]},
    )

    assert second.status_code == 200
    assert second.headers["etag"] != first.headers["etag"]
    assert len(second.json()) == 2


def test_health_and_error_responses_are_not_cached(client):
    health = client.get("/health")
    missing = client.get("/api/v1/versoes/9999")

    assert "etag" not in health.headers
    assert "cache-control" not in health.headers
    assert missing.status_code == 404
    assert "etag" not in missing.headers
    assert "cache-control" not in missing.headers


def test_cache_headers_are_exposed_to_cross_origin_browser_clients(client, db):
    criar_marca(db, "Fiat")
    db.commit()

    response = client.get(
        "/api/v1/marcas",
        headers={"Origin": "https://frontend.example"},
    )

    assert response.status_code == 200
    exposed = response.headers["access-control-expose-headers"].lower()
    assert "etag" in exposed
    assert "cache-control" in exposed
