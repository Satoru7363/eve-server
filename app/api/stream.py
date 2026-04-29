"""
Stream API — /api/v1/stream
"""
from fastapi import APIRouter, Query, HTTPException
from loguru import logger

from app.models.schemas import StreamResponse, TvType
from app.providers.registry import get_streams_parallel
from app.core import cache

router = APIRouter(prefix="/api/v1", tags=["stream"])


@router.get("/stream", response_model=StreamResponse)
async def get_stream(
    tmdb: str        = Query(..., description="TMDB ID"),
    type: TvType     = Query(TvType.MOVIE),
    season: int      = Query(1, ge=1),
    episode: int     = Query(1, ge=1),
    sources: str     = Query("", description="Comma-separated provider names, empty = all"),
):
    """
    يجلب روابط البث من كل المصادر المتاحة
    
    - **tmdb**: معرّف TMDB (مثال: 550)
    - **type**: movie | tv | anime
    - **season**: رقم الموسم (للمسلسلات)
    - **episode**: رقم الحلقة (للمسلسلات)
    """
    # Cache key
    ck = cache.cache_key("stream", tmdb, type.value, season, episode)
    cached = await cache.get(ck)
    if cached:
        logger.info(f"Cache HIT: {ck}")
        cached["cached"] = True
        return StreamResponse(**cached)

    provider_list = [s.strip() for s in sources.split(",") if s.strip()] if sources else None

    result = await get_streams_parallel(
        tmdb_id=tmdb,
        tv_type=type,
        season=season,
        episode=episode,
        provider_names=provider_list,
    )

    if result.success:
        await cache.set(ck, result.model_dump(), ttl=cache.TTL_STREAM)

    return result


@router.get("/stream/health")
async def stream_health():
    return {"status": "ok", "providers": 7}
