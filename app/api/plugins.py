"""
Plugin System API — /api/v1/plugins
يحمّل مزودين خارجيين من JSON manifests
"""
import json
import os
import importlib.util
from typing import List
from fastapi import APIRouter, HTTPException
from loguru import logger

from app.models.schemas import PluginManifest, PluginRegistry
from app.core.http_client import http

router = APIRouter(prefix="/api/v1/plugins", tags=["plugins"])

PLUGINS_DIR = "plugins"
REGISTRY_FILE = os.path.join(PLUGINS_DIR, "registry.json")

# Registry رسمي (يمكن تغييره)
OFFICIAL_REGISTRY_URL = "https://raw.githubusercontent.com/Satoru7363/eve-plugins/main/registry.json"


def _load_registry() -> List[PluginManifest]:
    if not os.path.exists(REGISTRY_FILE):
        return []
    try:
        with open(REGISTRY_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return [PluginManifest(**p) for p in data.get("plugins", [])]
    except Exception as e:
        logger.error(f"Load registry error: {e}")
        return []


def _save_registry(plugins: List[PluginManifest]):
    os.makedirs(PLUGINS_DIR, exist_ok=True)
    with open(REGISTRY_FILE, "w", encoding="utf-8") as f:
        json.dump({"plugins": [p.model_dump() for p in plugins]}, f, ensure_ascii=False, indent=2)


@router.get("/", response_model=PluginRegistry)
async def list_plugins():
    return PluginRegistry(plugins=_load_registry())


@router.get("/available")
async def available_plugins():
    """يجلب القائمة الرسمية من GitHub"""
    try:
        data = await http.get_json(OFFICIAL_REGISTRY_URL)
        if not data:
            raise HTTPException(404, "Cannot fetch plugin registry")
        return data
    except Exception as e:
        raise HTTPException(500, str(e))


@router.post("/install")
async def install_plugin(manifest_url: str):
    """يثبّت plugin من رابط manifest JSON"""
    try:
        data = await http.get_json(manifest_url)
        if not data:
            raise HTTPException(400, "Invalid manifest URL")

        manifest = PluginManifest(**data, installed=True, enabled=True)

        plugins = _load_registry()
        existing = [p for p in plugins if p.id != manifest.id]
        existing.append(manifest)
        _save_registry(existing)

        # تحميل كود الـ plugin
        plugin_code = await http.get(manifest.url)
        if plugin_code:
            plugin_path = os.path.join(PLUGINS_DIR, f"{manifest.id}.py")
            os.makedirs(PLUGINS_DIR, exist_ok=True)
            with open(plugin_path, "w", encoding="utf-8") as f:
                f.write(plugin_code)

            # تحميل ديناميكي
            spec = importlib.util.spec_from_file_location(manifest.id, plugin_path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)

            # تسجيل في الـ registry
            if hasattr(module, "get_provider"):
                from app.providers.registry import ALL_PROVIDERS
                provider = module.get_provider()
                ALL_PROVIDERS.append(provider)
                logger.info(f"Plugin {manifest.name} loaded ✅")

        return {"success": True, "plugin": manifest.model_dump()}
    except Exception as e:
        logger.error(f"Install plugin error: {e}")
        raise HTTPException(500, str(e))


@router.post("/toggle/{plugin_id}")
async def toggle_plugin(plugin_id: str):
    plugins = _load_registry()
    for p in plugins:
        if p.id == plugin_id:
            p.enabled = not p.enabled
            _save_registry(plugins)
            return {"plugin_id": plugin_id, "enabled": p.enabled}
    raise HTTPException(404, "Plugin not found")


@router.delete("/{plugin_id}")
async def delete_plugin(plugin_id: str):
    plugins = _load_registry()
    plugins = [p for p in plugins if p.id != plugin_id]
    _save_registry(plugins)

    plugin_path = os.path.join(PLUGINS_DIR, f"{plugin_id}.py")
    if os.path.exists(plugin_path):
        os.remove(plugin_path)

    return {"success": True, "deleted": plugin_id}
