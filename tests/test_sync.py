from datetime import UTC, datetime, timedelta

import pytest

from api.models.veiculo import (
    Marca,
    Modelo,
    ModeloAno,
    Versao,
    VersaoDetalhe,
    VersaoDetalheHistorico,
)
from scraper.sync import _processar_versao


def _hierarchy(db):
    marca = Marca(nome="Fiat")
    db.add(marca)
    db.flush()
    modelo = Modelo(
        marca_id=marca.id,
        nome="Uno",
        url="https://www.fichacompleta.com.br/carros/fiat/uno/",
    )
    db.add(modelo)
    db.flush()
    return marca, modelo


def _details(**overrides):
    values = {
        "combustivel": "Flex",
        "tanque_litros": 48.0,
        "consumo_cidade_alcool": 9.5,
        "consumo_cidade_gasolina": 13.2,
        "consumo_estrada_alcool": 10.5,
        "consumo_estrada_gasolina": 15.1,
        "cilindrada_cm3": 999,
        "cilindros": "3 em linha",
        "velocidade_max_kmh": 160,
        "zero_a_cem_segundos": 13.0,
        "comprimento_mm": 3820,
        "largura_mm": 1650,
        "altura_mm": 1480,
        "entre_eixos_mm": 2370,
        "peso_kg": 950,
        "porta_malas_litros": 280,
        "cambio": "Manual",
        "tracao": "Dianteira",
        "suspensao_dianteira": "Independente",
        "suspensao_traseira": "Eixo de torção",
        "freio_dianteiro": "Disco",
        "freio_traseiro": "Tambor",
    }
    values.update(overrides)
    return values


class FakeScraper:
    def __init__(self, details):
        self.details = details

    def detalhe_versao(self, url):
        return self.details


def _version_raw():
    return {
        "versao": "Attractive 1.0",
        "ano": 2020,
        "url": "https://www.fichacompleta.com.br/carros/fiat/uno-attractive-2020",
    }


def test_existing_sheet_is_updated_and_previous_snapshot_is_saved(db):
    marca, modelo = _hierarchy(db)
    year = ModeloAno(modelo_id=modelo.id, ano=2020)
    db.add(year)
    db.flush()
    version = Versao(
        modelo_ano_id=year.id,
        versao="Uno Attractive 1.0",
        url=_version_raw()["url"],
        ultima_verificacao_em=datetime.now(UTC) - timedelta(days=120),
    )
    db.add(version)
    db.flush()
    db.add(VersaoDetalhe(versao_id=version.id, **_details()))
    db.commit()

    updated = _details(consumo_cidade_gasolina=14.0)
    result = _processar_versao(db, FakeScraper(updated), marca, modelo, _version_raw())
    db.commit()

    assert result == "ATUALIZADA"
    refreshed = db.get(Versao, version.id)
    assert refreshed.detalhe.consumo_cidade_gasolina == 14.0

    history = db.query(VersaoDetalheHistorico).filter_by(versao_id=version.id).one()
    assert history.dados_anteriores["consumo_cidade_gasolina"] == 13.2
    assert history.dados_novos["consumo_cidade_gasolina"] == 14.0


def test_missing_scraped_fields_do_not_erase_existing_values(db):
    marca, modelo = _hierarchy(db)
    year = ModeloAno(modelo_id=modelo.id, ano=2020)
    db.add(year)
    db.flush()
    version = Versao(
        modelo_ano_id=year.id,
        versao="Uno Attractive 1.0",
        url=_version_raw()["url"],
    )
    db.add(version)
    db.flush()
    db.add(VersaoDetalhe(versao_id=version.id, **_details()))
    db.commit()

    partial = _details(consumo_cidade_gasolina=None, peso_kg=None)
    result = _processar_versao(db, FakeScraper(partial), marca, modelo, _version_raw())
    db.commit()

    assert result == "INALTERADA"
    refreshed = db.get(Versao, version.id)
    assert refreshed.detalhe.consumo_cidade_gasolina == 13.2
    assert refreshed.detalhe.peso_kg == 950
    assert db.query(VersaoDetalheHistorico).count() == 0


def test_new_version_is_inserted_with_source_metadata(db):
    marca, modelo = _hierarchy(db)
    result = _processar_versao(db, FakeScraper(_details()), marca, modelo, _version_raw())
    db.commit()

    assert result == "INSERIDA"
    version = db.query(Versao).one()
    assert version.fonte == "fichacompleta"
    assert version.fonte_url == _version_raw()["url"]
    assert version.ultima_verificacao_em is not None
    assert version.detalhe.cilindrada_cm3 == 999


def test_unrecognized_scrape_is_not_persisted(db):
    marca, modelo = _hierarchy(db)
    empty_details = {field: None for field in _details()}
    result = _processar_versao(
        db, FakeScraper(empty_details), marca, modelo, _version_raw()
    )
    db.commit()

    assert result == "FALHA"
    assert db.query(Versao).count() == 0



def test_live_sync_is_blocked_until_source_approval(monkeypatch):
    import scraper.sync as sync_module

    monkeypatch.setattr(
        sync_module.settings,
        "FICHACOMPLETA_SCRAPER_APPROVED",
        False,
    )
    monkeypatch.setattr(
        sync_module,
        "SessionLocal",
        lambda: pytest.fail("The scraper must not open the database while blocked."),
    )

    stats = sync_module.sync()

    assert stats.source_policy_blocked is True
    assert stats.marcas == 0
    assert stats.falhas == 0
