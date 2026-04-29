"""
Subtitles API — /api/v1/subtitles
OpenSubtitles + SubDL
"""
import json
from fastapi import APIRouter, Query
from loguru import logger

from app.models.schemas import SubtitleTrack, TvType
from app.core.http_client import http
from app.core import cache

router = APIRouter(prefix="/api/v1", tags=["subtitles"])

OS_KEY   = "cAp7jaOhDMqxt6RSY4zOkCfcbR85AJ81"
SUBDL_KEY = "A1XhC_wAyIY513OsWyccukDdx77TthU0"
UA = "EveStreamServer/1.0"


@router.get("/subtitles")
async def get_subtitles(
    tmdb:    str     = Query(...),
    type:    TvType  = Query(TvType.MOVIE),
    season:  int     = Query(1),
    episode: int     = Query(1),
    lang:    str     = Query("ar"),
):
    ck = cache.cache_key("sub", tmdb, type.value, season, episode, lang)
    cached = await cache.get(ck)
    if cached:
        return cached

    subtitles = []

    # OpenSubtitles
    os_sub = await _try_opensubtitles(tmdb, type, season, episode, lang)
    if os_sub:
        subtitles.append(os_sub)

    # SubDL fallback
    if not subtitles:
        sd_sub = await _try_subdl(tmdb, type, season, episode, lang)
        if sd_sub:
            subtitles.append(sd_sub)

    resp = {
        "success": bool(subtitles),
        "primary": subtitles[0].model_dump() if subtitles else None,
        "subtitles": [s.model_dump() for s in subtitles],
    }

    if subtitles:
        await cache.set(ck, resp, ttl=cache.TTL_SUBTITLE)

    return resp


async def _try_opensubtitles(tmdb, type, season, episode, lang) -> SubtitleTrack | None:
    try:
        params = f"tmdb_id={tmdb}&languages={lang}&type={'episode' if type=='tv' else 'movie'}"
        if type == TvType.TV:
            params += f"&season_number={season}&episode_number={episode}"

        data = await http.get_json(
            f"https://api.opensubtitles.com/api/v1/subtitles?{params}",
            headers={"Api-Key": OS_KEY, "User-Agent": UA}
        )
        if not data or not data.get("data"):
            return None

        subs = [s for s in data["data"] if s.get("attributes", {}).get("language") == lang]
        if not subs:
            return None

        subs.sort(key=lambda x: x.get("attributes", {}).get("ratings", 0), reverse=True)
        best = subs[0]
        file_id = best.get("attributes", {}).get("files", [{}])[0].get("file_id")
        if not file_id:
            return None

        dl = await http.post(
            "https://api.opensubtitles.com/api/v1/download",
            json_data={"file_id": file_id, "sub_format": "srt"},
            headers={"Api-Key": OS_KEY, "User-Agent": UA}
        )
        dl_data = json.loads(dl)
        link = dl_data.get("link", "")
        if not link:
            return None

        return SubtitleTrack(url=link, language=lang, label="عربي", format="srt")
    except Exception as e:
        logger.error(f"OpenSubtitles error: {e}")
        return None


async def _try_subdl(tmdb, type, season, episode, lang) -> SubtitleTrack | None:
    try:
        params = f"api_key={SUBDL_KEY}&tmdb_id={tmdb}&lang={lang.upper()}&type={'tv' if type==TvType.TV else 'movie'}&subs_per_page=5"
        if type == TvType.TV:
            params += f"&season_number={season}&episode_number={episode}"

        data = await http.get_json(f"https://api.subdl.com/api/v1/subtitles/search?{params}")
        if not data or not data.get("status") or not data.get("subtitles"):
            return None

        sub = data["subtitles"][0]
        url = f"https://dl.subdl.com{sub.get('url', '')}"
        return SubtitleTrack(url=url, language=lang, label="عربي", format="zip")
    except Exception as e:
        logger.error(f"SubDL error: {e}")
        return None
