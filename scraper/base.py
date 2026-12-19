import logging
import time
from abc import ABC, abstractmethod

import httpx
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": "veiculos-dados-br/2.1 (+https://github.com/4gu14r/veiculo-dados-br)",
    "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}


class ScrapeStructureError(RuntimeError):
    """Raised when an HTTP response does not match the expected source page structure."""


class BaseScraper(ABC):
    """Shared HTTP client and interface for vehicle data scrapers."""

    def __init__(self, delay: float = 1.5):
        self.delay = max(0.0, delay)
        self.client = httpx.Client(
            headers=HEADERS,
            timeout=httpx.Timeout(30.0, connect=10.0),
            follow_redirects=True,
            transport=httpx.HTTPTransport(retries=2),
        )

    def get(self, url: str) -> BeautifulSoup:
        if self.delay:
            time.sleep(self.delay)
        logger.debug("GET %s", url)
        response = self.client.get(url)
        response.raise_for_status()

        content_type = response.headers.get("content-type", "").lower()
        if content_type and "html" not in content_type:
            raise ScrapeStructureError(
                f"Expected an HTML response from {url}, received {content_type!r}"
            )

        if not response.text.strip():
            raise ScrapeStructureError(f"Empty HTML response from {url}")

        return BeautifulSoup(response.text, "lxml")

    @abstractmethod
    def listar_marcas(self) -> list[dict]:
        """Return dictionaries containing name and URL for each brand."""

    @abstractmethod
    def listar_modelos(self, marca_url: str) -> list[dict]:
        """Return dictionaries containing name and URL for each model."""

    @abstractmethod
    def listar_versoes(self, modelo_url: str) -> list[dict]:
        """Return dictionaries containing version, year and URL."""

    @abstractmethod
    def detalhe_versao(self, versao_url: str) -> dict:
        """Return the technical fields extracted from one version page."""

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.client.close()
