"""
Anime Providers:
- HiAnimeProvider (zoro.to / hianime.to)
- GogoAnimeProvider
- AnimePaheProvider
"""
import re
import json
from typing import List, Optional
from urllib.parse import quote_plus

from app.models.schemas import (
    SearchResult, MediaDetails, StreamSource, Episode, Season, TvType
)
from app.providers.base_provider import BaseProvider
from app.core.http_client import http, cf_killer
from app.core.extractor import find_m3u8, find_mp4, find_iframe, resolve_url


# ══════════════════════════════════════════════════════════
#  HiAnime (zoro.to / hianime.to)
# ══════════════════════════════════════════════════════════

class HiAnimeProvider(BaseProvider):

    @property
    def name(self): return "HiAnime"

    @property
    def base_url(self): return "https://hianime.to"

    @property
    def supported_types(self): return [TvType.ANIME]

    @property
    def priority(self): return 10

    @property
    def use_cloudflare_bypass(self): return True

    async def search(self, query: str, tv_type=None) -> List[SearchResult]:
        results = []
        try:
            url = f"{self.base_url}/search?keyword={quote_plus(query)}"
            html, _ = await cf_killer.get(url)
            if not html:
                return []

            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html, "lxml")

            for item in soup.select(".film_list-wrap .flw-item")[:20]:
                a = item.select_one("a.film-name")
                if not a:
                    continue
                img = item.select_one("img")
                title = a.get_text(strip=True)
                href = a.get("href", "")
                if not href.startswith("http"):
                    href = self.base_url + href
                poster = img.get("data-src", img.get("src", "")) if img else ""

                results.append(SearchResult(
                    id=href, title=title, poster_url=poster,
                    type=TvType.ANIME, source=self.name, source_url=href
                ))
        except Exception as e:
            self.error(f"search: {e}")
        return results

    async def get_details(self, source_url: str) -> Optional[MediaDetails]:
        try:
            html, _ = await cf_killer.get(source_url)
            if not html:
                return None

            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html, "lxml")

            title_el = soup.select_one(".anisc-detail .film-name")
            title = title_el.get_text(strip=True) if title_el else ""

            poster_el = soup.select_one(".film-poster img")
            poster = poster_el.get("src", poster_el.get("data-src", "")) if poster_el else ""

            desc_el = soup.select_one(".film-description .text")
            desc = desc_el.get_text(strip=True) if desc_el else ""

            # Fetch episodes via API
            anime_id = source_url.split("-")[-1].rstrip("/")
            ep_data = await http.get_json(
                f"{self.base_url}/ajax/v2/episode/list/{anime_id}",
                referer=source_url
            )

            episodes = []
            if ep_data and ep_data.get("html"):
                ep_soup = BeautifulSoup(ep_data["html"], "lxml")
                for i, ep_a in enumerate(ep_soup.select("a.ep-item")):
                    ep_num = int(ep_a.get("data-number", i + 1))
                    ep_id = ep_a.get("data-id", "")
                    ep_title = ep_a.get("title", f"الحلقة {ep_num}")
                    episodes.append(Episode(
                        number=ep_num,
                        title=ep_title,
                        url=f"hianime_ep:{ep_id}",
                        season=1,
                    ))

            return MediaDetails(
                id=source_url, title=title, description=desc,
                poster_url=poster, type=TvType.ANIME,
                source=self.name, source_url=source_url,
                seasons=[Season(number=1, episodes=episodes)] if episodes else []
            )
        except Exception as e:
            self.error(f"get_details: {e}")
            return None

    async def get_streams(self, source_url: str, season: int = 1, episode: int = 1) -> List[StreamSource]:
        try:
            # source_url = "hianime_ep:EP_ID" أو URL عادي
            if source_url.startswith("hianime_ep:"):
                ep_id = source_url.split(":")[1]
            else:
                # ابحث عن الحلقة
                details = await self.get_details(source_url)
                if not details or not details.seasons:
                    return []
                target_ep = None
                for ep in details.seasons[0].episodes:
                    if ep.number == episode:
                        target_ep = ep
                        break
                if not target_ep:
                    return []
                ep_id = target_ep.url.split(":")[1]

            # جلب الـ servers
            servers_data = await http.get_json(
                f"{self.base_url}/ajax/v2/episode/servers?episodeId={ep_id}",
                referer=self.base_url
            )
            if not servers_data or not servers_data.get("html"):
                return []

            from bs4 import BeautifulSoup
            sv_soup = BeautifulSoup(servers_data["html"], "lxml")

            streams = []
            for server in sv_soup.select(".server-item")[:3]:
                sv_id = server.get("data-id", "")
                if not sv_id:
                    continue

                src_data = await http.get_json(
                    f"{self.base_url}/ajax/v2/episode/sources?id={sv_id}",
                    referer=self.base_url
                )
                if not src_data:
                    continue

                link = src_data.get("link") or src_data.get("url") or src_data.get("sources", [{}])[0].get("file", "")
                if link:
                    streams.append(self.make_stream(link, referer=self.base_url))

            return streams

        except Exception as e:
            self.error(f"get_streams: {e}")
            return []


# ══════════════════════════════════════════════════════════
#  GogoAnime
# ══════════════════════════════════════════════════════════

class GogoAnimeProvider(BaseProvider):

    @property
    def name(self): return "GogoAnime"

    @property
    def base_url(self): return "https://gogoanime.hu"

    @property
    def supported_types(self): return [TvType.ANIME]

    @property
    def priority(self): return 11

    async def search(self, query: str, tv_type=None) -> List[SearchResult]:
        results = []
        try:
            data = await http.get_json(
                f"https://ajax.gogocdn.net/site/loadAjaxSearch?keyword={quote_plus(query)}&id=-1&link_web={self.base_url}/",
                referer=self.base_url
            )
            if not data or not data.get("content"):
                return []

            from bs4 import BeautifulSoup
            soup = BeautifulSoup(data["content"], "lxml")

            for a in soup.select("a")[:20]:
                href = a.get("href", "")
                title = a.get_text(strip=True)
                if href and title:
                    full_url = href if href.startswith("http") else self.base_url + href
                    results.append(SearchResult(
                        id=full_url, title=title, type=TvType.ANIME,
                        source=self.name, source_url=full_url
                    ))
        except Exception as e:
            self.error(f"search: {e}")
        return results

    async def get_details(self, source_url: str) -> Optional[MediaDetails]:
        return None  # Simple implementation

    async def get_streams(self, source_url: str, season: int = 1, episode: int = 1) -> List[StreamSource]:
        try:
            slug = source_url.rstrip("/").split("/")[-1]
            ep_url = f"{self.base_url}/{slug}-episode-{episode}"

            html = await http.get(ep_url, referer=self.base_url)
            if not html:
                return []

            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html, "lxml")

            iframe = soup.select_one("iframe[src*=vidstreaming], iframe[src*=gogoplay], iframe[src*=embed]")
            if not iframe:
                return []

            iframe_src = iframe.get("src", "")
            if iframe_src.startswith("//"):
                iframe_src = "https:" + iframe_src

            # Intercept m3u8
            stream_url = await cf_killer.intercept_m3u8(iframe_src)
            if not stream_url:
                iframe_html = await http.get(iframe_src, referer=ep_url)
                stream_url = find_m3u8(iframe_html) or find_mp4(iframe_html)

            if stream_url:
                return [self.make_stream(stream_url, referer=iframe_src)]
            return []

        except Exception as e:
            self.error(f"get_streams: {e}")
            return []


# ══════════════════════════════════════════════════════════
#  AnimePahe
# ══════════════════════════════════════════════════════════

class AnimePaheProvider(BaseProvider):

    @property
    def name(self): return "AnimePahe"

    @property
    def base_url(self): return "https://animepahe.ru"

    @property
    def supported_types(self): return [TvType.ANIME]

    @property
    def priority(self): return 12

    async def search(self, query: str, tv_type=None) -> List[SearchResult]:
        results = []
        try:
            data = await http.get_json(
                f"{self.base_url}/api?m=search&q={quote_plus(query)}",
                referer=self.base_url
            )
            if not data or not data.get("data"):
                return []

            for item in data["data"][:10]:
                results.append(SearchResult(
                    id=f"{self.base_url}/anime/{item.get('session', '')}",
                    title=item.get("title", ""),
                    poster_url=item.get("poster", ""),
                    year=item.get("year"),
                    type=TvType.ANIME,
                    source=self.name,
                    source_url=f"{self.base_url}/anime/{item.get('session', '')}",
                ))
        except Exception as e:
            self.error(f"search: {e}")
        return results

    async def get_details(self, source_url: str) -> Optional[MediaDetails]:
        return None

    async def get_streams(self, source_url: str, season: int = 1, episode: int = 1) -> List[StreamSource]:
        try:
            session = source_url.split("/")[-1]

            # جلب الحلقات
            ep_data = await http.get_json(
                f"{self.base_url}/api?m=release&id={session}&sort=episode_asc&page=1",
                referer=self.base_url
            )
            if not ep_data or not ep_data.get("data"):
                return []

            target_ep = None
            for ep in ep_data["data"]:
                if ep.get("episode") == episode:
                    target_ep = ep
                    break

            if not target_ep:
                target_ep = ep_data["data"][episode - 1] if episode <= len(ep_data["data"]) else None

            if not target_ep:
                return []

            ep_session = target_ep.get("session", "")
            ep_page = await http.get(
                f"{self.base_url}/play/{session}/{ep_session}",
                referer=self.base_url
            )

            stream_url = find_m3u8(ep_page) or find_mp4(ep_page)
            if stream_url:
                return [self.make_stream(stream_url, referer=self.base_url)]

            return []
        except Exception as e:
            self.error(f"get_streams: {e}")
            return []
