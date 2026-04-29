"""
Eve Stream Server — FastAPI Application
Production-ready for 5000+ daily users
"""
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from loguru import logger

from app.api import stream, search, subtitles, plugins
from app.core import cache
from app.core.http_client import cf_killer


# ══════════════════════════════════════════════════════════
#  Startup / Shutdown
# ══════════════════════════════════════════════════════════

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logger.info("🚀 Eve Stream Server starting...")

    # Cache
    redis_url = os.getenv("REDIS_URL", "redis://localhost:6379")
    await cache.init_cache(redis_url)

    # Playwright (Cloudflare bypass)
    await cf_killer.initialize()

    logger.info("✅ Server ready")
    yield

    # Shutdown
    logger.info("👋 Shutting down...")
    await cf_killer.close()
    from app.core.http_client import http
    await http.close()


# ══════════════════════════════════════════════════════════
#  App
# ══════════════════════════════════════════════════════════

app = FastAPI(
    title="Eve Stream API",
    description="Stream extraction server for Eve Cinema app",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

# ── Middleware ────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["*"],
)
app.add_middleware(GZipMiddleware, minimum_size=500)

# ── Routers ───────────────────────────────────────────────
app.include_router(stream.router)
app.include_router(search.router)
app.include_router(subtitles.router)
app.include_router(plugins.router)


# ══════════════════════════════════════════════════════════
#  Global Exception Handler
# ══════════════════════════════════════════════════════════

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled error: {exc} | {request.url}")
    return JSONResponse(
        status_code=500,
        content={"success": False, "error": "Internal server error"}
    )


# ══════════════════════════════════════════════════════════
#  Health Check
# ══════════════════════════════════════════════════════════

@app.get("/health")
async def health():
    return {
        "status": "ok",
        "version": "1.0.0",
        "providers": 7,
        "cache": "active",
    }


@app.get("/")
async def root():
    return {
        "name": "Eve Stream Server",
        "docs": "/docs",
        "endpoints": [
            "GET /api/v1/stream?tmdb=550&type=movie",
            "GET /api/v1/search?q=fight+club",
            "GET /api/v1/subtitles?tmdb=550&type=movie",
            "GET /api/v1/plugins",
        ]
    }


# ══════════════════════════════════════════════════════════
#  Run
# ══════════════════════════════════════════════════════════

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=int(os.getenv("PORT", 8000)),
        workers=int(os.getenv("WORKERS", 4)),
        log_level="info",
    )
