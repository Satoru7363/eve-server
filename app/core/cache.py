"""
Eve Cache System
Redis primary, in-memory fallback
"""
import json
import time
from typing import Optional, Any
from loguru import logger

try:
    import redis.asyncio as aioredis
    REDIS_AVAILABLE = True
except ImportError:
    REDIS_AVAILABLE = False

# In-memory fallback
_mem_cache: dict = {}
_mem_expiry: dict = {}

_redis: Optional[Any] = None


async def init_cache(redis_url: str = "redis://localhost:6379"):
    global _redis
    if not REDIS_AVAILABLE:
        logger.warning("Redis not available, using in-memory cache")
        return
    try:
        _redis = aioredis.from_url(redis_url, encoding="utf-8", decode_responses=True)
        await _redis.ping()
        logger.info("Redis connected ✅")
    except Exception as e:
        logger.warning(f"Redis unavailable ({e}), using in-memory cache")
        _redis = None


async def get(key: str) -> Optional[Any]:
    # Redis first
    if _redis:
        try:
            val = await _redis.get(key)
            if val:
                return json.loads(val)
        except Exception:
            pass

    # In-memory fallback
    if key in _mem_cache:
        if _mem_expiry.get(key, 0) > time.time():
            return _mem_cache[key]
        else:
            del _mem_cache[key]
            _mem_expiry.pop(key, None)
    return None


async def set(key: str, value: Any, ttl: int = 1800):
    """ttl in seconds. Default 30 minutes"""
    serialized = json.dumps(value, ensure_ascii=False, default=str)

    if _redis:
        try:
            await _redis.setex(key, ttl, serialized)
            return
        except Exception:
            pass

    # In-memory fallback
    _mem_cache[key] = value
    _mem_expiry[key] = time.time() + ttl


async def delete(key: str):
    if _redis:
        try:
            await _redis.delete(key)
        except Exception:
            pass
    _mem_cache.pop(key, None)
    _mem_expiry.pop(key, None)


def cache_key(*parts) -> str:
    return ":".join(str(p) for p in parts)


# Cache TTLs
TTL_STREAM    = 1800    # 30 min  — روابط البث تنتهي
TTL_DETAILS   = 86400   # 24 hours — تفاصيل المحتوى
TTL_SEARCH    = 3600    # 1 hour   — نتائج البحث
TTL_SUBTITLE  = 86400   # 24 hours — روابط الترجمة
