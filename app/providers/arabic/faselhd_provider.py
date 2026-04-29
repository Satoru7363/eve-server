"""
FaselHD Provider — www.faselhd.care
Based on CloudStream FaselHDProvider (Kotlin → Python)
يستخدم Playwright لتجاوز Cloudflare
"""
import re
from typing import List, Optional
from urllib.parse import quote_plus

from app.models.schemas import (
    SearchResult, MediaDetails, StreamSource, Episode, Season, TvType, Quality
)
from app.providers.base_provider import BaseProvider
from app.core.http_client import http, cf_killer
from app.core.extractor import find_m3u8, find_mp4, find_iframe, resolve_url


class FaselHDProvider(BaseProvider):

    @property
    def name(self): return "FaselHD"

    @property
    def base_url(self): return "https://www.faselhd.care"

    @property
    def alt_url(self): return "https://www.faselhd.club"

    @property
    def supported_types(self): return [TvType.MOVIE, TvType.TV, TvType.ANIME]

    @property
    def priority(self): return 6

    @property
    def use_cloudflare_bypass(self): return True

    # ══════════════════════════════════════════════════
    #  Search
    # ══════════════════════════════════════════════════

    async def search(self, query: str, tv_type=None) -> List[SearchResult]:
        results = []
        try:
            url = f"{self.base_url}/?s={quote_plus(query)}"
            html, _ = await cf_killer.get(url)

            if "Just a moment" in html or len(html) < 500:
                url = f"{self.alt_url}/?s={quote_plus(query)}"
                html, _ = await cf_killer.get(url)

            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html, "lxml")

            items = soup.select("div#postList div.postDiv") or soup.select(".postDiv")

            for item in items[:20]:
                a = item.select_one("a")
                if not a:
                    continue

                img = item.select_one("img")
                title_raw = img.get("alt", "") if img else a.get_text(strip=True)

                # تنظيف العنوان
                title = re.sub(
                    r"الموسم الأول|برنامج|فيلم|مترجم|اون لاين|مسلسل|مشاهدة|انمي|أنمي",
                    "", title_raw
                ).strip()

                poster = img.get("data-src") or img.get("src", "") if img else ""
                href = a.get("href", "")
                quality_el = item.select_one(".quality")
                quality = quality_el.get_text(strip=True) if quality_el else ""

                tv_t = TvType.MOVIE if "فيلم" in title_raw else TvType.TV

                results.append(SearchResult(
                    id=href,
                    title=title,
                    poster_url=poster,
                    type=tv_t,
                    source=self.name,
                    source_url=href,
                ))

        except Exception as e:
            self.error(f"search error: {e}")

        return results

    # ══════════════════════════════════════════════════
    #  Details
    # ══════════════════════════════════════════════════

    async def get_details(self, source_url: str) -> Optional[MediaDetails]:
        try:
            html, _ = await cf_killer.get(source_url)
            if "Just a moment" in html:
                return None

            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html, "lxml")

            # هل فيلم أم مسلسل؟
            is_movie = len(soup.select("div.epAll")) == 0

            title_raw = soup.select_one("title")
            title = title_raw.get_text().replace("- فاصل إعلاني", "").strip() if title_raw else ""
            title = re.sub(r"الموسم الأول|برنامج|فيلم|مترجم|اون لاين|مسلسل|مشاهدة|انمي|أنمي", "", title).strip()

            poster = (soup.select_one("div.posterImg img") or {})
            poster_url = poster.get("src", "") if poster else ""

            synopsis_el = soup.select_one("div.singleDesc p")
            synopsis = synopsis_el.get_text(strip=True) if synopsis_el else ""

            if is_movie:
                return MediaDetails(
                    id=source_url,
                    title=title,
                    description=synopsis,
                    poster_url=poster_url,
                    type=TvType.MOVIE,
                    source=self.name,
                    source_url=source_url,
                )

            # مسلسل — استخراج الحلقات
            seasons = []
            season_divs = soup.select("div.seasonDiv")

            # الموسم النشط
            active_div = soup.select_one("div.seasonDiv.active")
            current_season_num = 1

            episodes_active = []
            for ep_a in soup.select("div.epAll a"):
                ep_num_match = re.search(r"\d+", ep_a.get_text())
                ep_num = int(ep_num_match.group()) if ep_num_match else 0
                episodes_active.append(Episode(
                    number=ep_num,
                    title=ep_a.get_text(strip=True),
                    url=ep_a.get("href", ""),
                    season=current_season_num,
                ))

            if episodes_active:
                seasons.append(Season(
                    number=current_season_num,
                    episodes=episodes_active
                ))

            # باقي المواسم
            for i, season_div in enumerate(season_divs):
                if season_div.has_attr("class") and "active" in season_div["class"]:
                    continue

                onclick = season_div.get("onclick", "")
                p_id = re.sub(r".*[/?]p=|'|\)", "", onclick).strip()
                if not p_id:
                    continue

                season_num = i + 1
                season_html, _ = await cf_killer.get(f"{self.base_url}/?p={p_id}")
                if not season_html or "Just a moment" in season_html:
                    continue

                season_soup = BeautifulSoup(season_html, "lxml")
                eps = []
                for ep_a in season_soup.select("div.epAll a"):
                    ep_num_match = re.search(r"\d+", ep_a.get_text())
                    ep_num = int(ep_num_match.group()) if ep_num_match else 0
                    eps.append(Episode(
                        number=ep_num,
                        title=ep_a.get_text(strip=True),
                        url=ep_a.get("href", ""),
                        season=season_num,
                    ))

                if eps:
                    seasons.append(Season(number=season_num, episodes=eps))

            return MediaDetails(
                id=source_url,
                title=title,
                description=synopsis,
                poster_url=poster_url,
                type=TvType.TV,
                source=self.name,
                source_url=source_url,
                seasons=seasons,
            )

        except Exception as e:
            self.error(f"get_details error: {e}")
            return None

    # ══════════════════════════════════════════════════
    #  Streams
    # ══════════════════════════════════════════════════

    async def get_streams(self, source_url: str, season: int = 1, episode: int = 1) -> List[StreamSource]:
        try:
            target_url = source_url

            # إذا كان مسلسل، جلب رابط الحلقة
            if "tv:" in source_url or "s=" in source_url:
                details = await self.get_details(source_url.split("|")[0])
                if details and details.seasons:
                    for s in details.seasons:
                        if s.number == season:
                            for ep in s.episodes:
                                if ep.number == episode:
                                    target_url = ep.url
                                    break

            html, _ = await cf_killer.get(target_url)
            if not html or "Just a moment" in html:
                return []

            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html, "lxml")

            # رابط تحميل مباشر (الأسرع والأضمن)
            dl_links = soup.select(".downloadLinks a, .dl-link a")
            for dl in dl_links:
                href = dl.get("href", "")
                if href and (".mp4" in href or "/download/" in href):
                    self.log(f"Direct download: {href[:60]}")
                    return [self.make_stream(href, referer=target_url)]

            # iframe
            iframe = soup.select_one("iframe[name='player_iframe'], iframe[src*='player']")
            if not iframe:
                iframe = soup.select_one("iframe")

            if not iframe:
                return []

            iframe_src = iframe.get("src", "")
            if not iframe_src:
                return []

            # Playwright لاعتراض m3u8
            stream_url = await cf_killer.intercept_m3u8(iframe_src)
            if stream_url:
                return [self.make_stream(stream_url, referer=iframe_src)]

            # fallback — OkHttp
            iframe_html = await http.get(iframe_src, referer=target_url)
            stream_url = find_m3u8(iframe_html) or find_mp4(iframe_html)
            if stream_url:
                return [self.make_stream(stream_url, referer=iframe_src)]

            return []

        except Exception as e:
            self.error(f"get_streams error: {e}")
            return []
