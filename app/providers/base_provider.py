"""
Base Provider — CloudStream MainAPI equivalent
All providers inherit from this
"""
from abc import ABC, abstractmethod
from typing import List, Optional
from app.models.schemas import SearchResult, MediaDetails, StreamSource, SubtitleTrack, TvType
from app.core.http_client import http, cf_killer
from app.core.extractor import find_stream, find_m3u8, find_mp4, find_iframe, resolve_url, resolve_iframe_chain
from loguru import logger


class BaseProvider(ABC):

    @property
    @abstractmethod
    def name(self) -> str: ...

    @property
    @abstractmethod
    def base_url(self) -> str: ...

    @property
    @abstractmethod
    def supported_types(self) -> List[TvType]: ...

    @property
    def priority(self) -> int:
        return 99

    @property
    def use_cloudflare_bypass(self) -> bool:
        return False

    # ── HTTP shortcuts ─────────────────────────────────
    async def get(self, url: str, referer: str = "") -> str:
        if self.use_cloudflare_bypass:
            html, _ = await cf_killer.get(url)
            return html
        return await http.get(url, referer=referer or self.base_url)

    async def get_doc(self, url: str, referer: str = ""):
        from bs4 import BeautifulSoup
        html = await self.get(url, referer)
        return BeautifulSoup(html, "lxml")

    async def get_json(self, url: str, referer: str = ""):
        return await http.get_json(url, referer=referer or self.base_url)

    # ── Abstract methods ───────────────────────────────
    @abstractmethod
    async def search(self, query: str, tv_type: Optional[TvType] = None) -> List[SearchResult]:
        ...

    @abstractmethod
    async def get_details(self, source_url: str) -> Optional[MediaDetails]:
        ...

    @abstractmethod
    async def get_streams(
        self,
        source_url: str,
        season: int = 1,
        episode: int = 1,
    ) -> List[StreamSource]:
        ...

    # ── Helper to extract stream from page ────────────
    async def extract_stream_from_page(self, url: str, referer: str = "") -> Optional[str]:
        try:
            stream = await resolve_iframe_chain(url, referer or self.base_url, depth=3)
            if stream:
                return stream

            # إذا فشل OkHttp، جرب Playwright
            if self.use_cloudflare_bypass:
                stream = await cf_killer.intercept_m3u8(url)
                return stream

            return None
        except Exception as e:
            logger.error(f"[{self.name}] extract_stream_from_page error: {e}")
            return None

    def make_stream(self, url: str, quality: str = "Auto",
                    referer: str = "", priority: int = None) -> StreamSource:
        from app.models.schemas import Quality
        return StreamSource(
            url=url,
            source_name=self.name,
            quality=Quality.AUTO,
            priority=priority or self.priority,
            referer=referer or self.base_url,
            is_m3u8=".m3u8" in url,
            is_direct=".mp4" in url,
            headers={"Referer": referer or self.base_url} if referer else {},
        )

    def log(self, msg: str):
        logger.info(f"[{self.name}] {msg}")

    def warn(self, msg: str):
        logger.warning(f"[{self.name}] {msg}")

    def error(self, msg: str):
        logger.error(f"[{self.name}] {msg}")
