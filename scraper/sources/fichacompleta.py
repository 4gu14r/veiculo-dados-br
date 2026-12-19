"""
Scraper for https://www.fichacompleta.com.br/.

The parser distinguishes an empty result from an unexpected HTML structure.
This prevents a source redesign from being interpreted as a successful
collection with zero vehicles.
"""

import logging
import re
from urllib.parse import urljoin, urlparse

from scraper.base import BaseScraper, ScrapeStructureError

logger = logging.getLogger(__name__)

BASE_URL = "https://www.fichacompleta.com.br"
SOURCE_HOST = urlparse(BASE_URL).netloc


def _texto(tag) -> str | None:
    if tag is None:
        return None
    return re.sub(r"\s+", " ", tag.get_text()).strip() or None


def _float(valor: str | None) -> float | None:
    """Parse Brazilian and international numeric representations safely."""
    if not valor:
        return None

    raw = re.sub(r"[^\d,.\-]", "", valor.replace("\u00a0", ""))
    if not raw or raw in {"-", ".", ","}:
        return None

    if "," in raw and "." in raw:
        if raw.rfind(",") > raw.rfind("."):
            raw = raw.replace(".", "").replace(",", ".")
        else:
            raw = raw.replace(",", "")
    elif "," in raw:
        raw = raw.replace(",", ".")
    elif raw.count(".") > 1:
        parts = raw.split(".")
        raw = "".join(parts[:-1]) + "." + parts[-1]
    elif "." in raw:
        integer_part, fractional_part = raw.split(".", 1)
        if len(fractional_part) == 3 and len(integer_part.lstrip("-")) <= 3:
            raw = integer_part + fractional_part

    try:
        return float(raw)
    except ValueError:
        logger.debug("Could not parse numeric value %r", valor)
        return None


def _int(valor: str | None) -> int | None:
    parsed = _float(valor)
    return int(parsed) if parsed is not None else None


def _source_url(url: str) -> str:
    absolute = urljoin(BASE_URL + "/", url)
    parsed = urlparse(absolute)
    if parsed.scheme not in {"http", "https"} or parsed.netloc != SOURCE_HOST:
        raise ScrapeStructureError(f"Unexpected external source URL: {absolute}")
    return absolute


class FichaCompletaScraper(BaseScraper):
    def listar_marcas(self) -> list[dict]:
        soup = self.get(BASE_URL + "/carros/marcas/")
        marcas = []
        seen = set()

        for anchor in soup.select("a[href*='/carros/']"):
            nome = _texto(anchor)
            href = anchor.get("href", "")
            if not nome or not href:
                continue

            url = urljoin(BASE_URL + "/", href)
            path = urlparse(url).path.rstrip("/")
            if path in {"/carros", "/carros/marcas"} or "comparativo" in path.lower():
                continue

            try:
                url = _source_url(url)
            except ScrapeStructureError:
                continue

            if url not in seen:
                seen.add(url)
                marcas.append({"nome": nome, "url": url})

        if not marcas:
            raise ScrapeStructureError(
                "No brand links were found on the brands page; the source structure may have changed."
            )

        logger.info("Found %d brands", len(marcas))
        return marcas

    def listar_modelos(self, marca_url: str) -> list[dict]:
        marca_url = _source_url(marca_url)
        soup = self.get(marca_url)
        marca_path = urlparse(marca_url).path.rstrip("/") + "/"
        modelos = []
        seen = set()

        for anchor in soup.select("a[href*='/carros/']"):
            nome = _texto(anchor)
            href = anchor.get("href", "")
            if not nome or not href:
                continue

            try:
                absolute = _source_url(urljoin(marca_url, href))
            except ScrapeStructureError:
                continue

            path = urlparse(absolute).path
            if not path.startswith(marca_path) or path.rstrip("/") == marca_path.rstrip("/"):
                continue
            if re.search(r"/\d{4}/?$", path):
                continue
            if absolute in seen:
                continue

            seen.add(absolute)
            modelos.append({"nome": nome, "url": absolute})

        if not modelos:
            raise ScrapeStructureError(
                f"No model links were found for {marca_url}; refusing to treat this as an empty catalogue."
            )

        logger.info("Found %d models for %s", len(modelos), marca_url)
        return modelos

    def listar_versoes(self, modelo_url: str) -> list[dict]:
        """Extract unique version/year cards and reject pages with a missing container."""
        modelo_url = _source_url(modelo_url)
        soup = self.get(modelo_url)
        container = soup.select_one(".ver-list")
        if container is None:
            raise ScrapeStructureError(
                f"Version-list container '.ver-list' was not found on {modelo_url}."
            )

        cards = container.select(".ver-card")
        versoes = []
        seen = set()
        invalid_cards = 0

        for card in cards:
            link_tag = card.select_one("a.ver-card__link")
            year_tag = card.select_one(".ver-card__year")
            name_tag = card.select_one(".ver-card__name")
            if not link_tag or not year_tag or not name_tag:
                invalid_cards += 1
                continue

            nome = _texto(name_tag)
            href = link_tag.get("href", "")
            year_text = _texto(year_tag)
            if not nome or not href or not year_text:
                invalid_cards += 1
                continue

            try:
                ano = int(year_text)
            except ValueError:
                invalid_cards += 1
                continue

            if ano < 1886 or ano > 2100:
                invalid_cards += 1
                continue

            url = _source_url(urljoin(modelo_url, href))
            key = (nome.casefold(), ano)
            if key in seen:
                logger.debug("Ignoring duplicate version card: %s (%d)", nome, ano)
                continue

            seen.add(key)
            versoes.append({"versao": nome, "ano": ano, "url": url})

        if cards and not versoes:
            raise ScrapeStructureError(
                f"The version-list container on {modelo_url} exists, but none of its cards could be parsed."
            )

        if invalid_cards:
            logger.warning("Skipped %d malformed version cards on %s", invalid_cards, modelo_url)

        logger.info("Found %d unique versions for %s", len(versoes), modelo_url)
        return versoes

    def detalhe_versao(self, versao_url: str) -> dict:
        """Extract known technical fields and reject pages with no usable specifications."""
        versao_url = _source_url(versao_url)
        soup = self.get(versao_url)
        items = soup.select(".ent-spec-item")
        if not items:
            raise ScrapeStructureError(
                f"No technical specification items '.ent-spec-item' were found on {versao_url}."
            )

        def campo(label: str, grupo: str | None = None) -> str | None:
            for item in items:
                label_tag = item.select_one(".ent-spec-label")
                value_tag = item.select_one(".ent-spec-value")
                if not label_tag or not value_tag:
                    continue

                label_text = (_texto(label_tag) or "").casefold()
                if label.casefold() not in label_text:
                    continue

                if grupo:
                    group = item.find_parent(class_="ent-ficha-group")
                    title_tag = group.select_one(".ent-ficha-group__title") if group else None
                    title = (_texto(title_tag) or "").casefold()
                    if grupo.casefold() not in title:
                        continue

                return _texto(value_tag)
            return None

        details = {
            "combustivel": campo("Combustível"),
            "tanque_litros": _float(campo("Tanque de combustível")),
            "consumo_cidade_alcool": _float(campo("Urbano (A)", grupo="Consumo")),
            "consumo_cidade_gasolina": _float(campo("Urbano (G)", grupo="Consumo")),
            "consumo_estrada_alcool": _float(campo("Rodoviário (A)", grupo="Consumo")),
            "consumo_estrada_gasolina": _float(campo("Rodoviário (G)", grupo="Consumo")),
            "cilindrada_cm3": _int(campo("Cilindrada", grupo="Motor")),
            "cilindros": campo("Cilindros", grupo="Motor"),
            "velocidade_max_kmh": _int(campo("Velocidade máxima", grupo="Desempenho")),
            "zero_a_cem_segundos": _float(campo("Aceleração 0-100", grupo="Desempenho")),
            "comprimento_mm": _int(campo("Comprimento", grupo="Dimensões")),
            "largura_mm": _int(campo("Largura", grupo="Dimensões") or campo("Largura")),
            "altura_mm": _int(campo("Altura", grupo="Dimensões")),
            "entre_eixos_mm": _int(campo("Distância entre-eixos", grupo="Dimensões")),
            "peso_kg": _int(campo("Peso", grupo="Dimensões")),
            "porta_malas_litros": _int(campo("Porta-malas", grupo="Dimensões")),
            "cambio": campo("Câmbio", grupo="Transmissão"),
            "tracao": campo("Tração", grupo="Transmissão"),
            "suspensao_dianteira": campo("Dianteira", grupo="Suspensão"),
            "suspensao_traseira": campo("Traseira", grupo="Suspensão"),
            "freio_dianteiro": campo("Dianteiros", grupo="Freios"),
            "freio_traseiro": campo("Traseiros", grupo="Freios"),
        }

        usable_values = [
            value for value in details.values()
            if value is not None and value != ""
        ]
        if not usable_values:
            raise ScrapeStructureError(
                f"Technical specification markup exists but no known fields were extracted from {versao_url}."
            )

        return details
