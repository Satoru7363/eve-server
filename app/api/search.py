"""
Search API — /api/v1/search
"""
from fastapi import APIRouter, Query
from typing import Optional
from loguru import logger

from app.models.schemas import TvType
from app.providers.registry import search_all_providers
from app.core import cache

router = APIRouter(prefix="/api/v1", tags=["search"])


@router.get("/search")
async def search(
    q:       str            = Query(..., min_length=2),
    type:    Optional[TvType] = Query(None),
    sources: str            = Query(""),
):
    ck = cache.cache_key("search", q, str(type), sources)
    cached = await cache.get(ck)
    if cached:
        return cached

    provider_list = [s.strip() for s in sources.split(",") if s.strip()] if sources else None
    results = await search_all_providers(q, tv_type=type, providers_filter=provider_list)

    resp = {
        "query": q,
        "results": [r.model_dump() for r in results],
        "total": len(results)
    }
    await cache.set(ck, resp, ttl=cache.TTL_SEARCH)
    return resp
