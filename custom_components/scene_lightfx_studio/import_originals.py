"""Non-destructive imports from the two original integrations."""
import os

from homeassistant.helpers.storage import Store

from .file_utils import CUSTOM_DIR, async_reload_preset_data
from .migrate import _copy_custom


async def import_originals(hass, data):
    result = {"scenes": 0, "scenes_skipped": 0, "custom_files": 0, "layouts": 0, "profiles": 0, "groups": 0, "conflicts": [], "missing_entities": []}
    source_scenes = await Store(hass, 1, "scene_studio.saved_scenes").async_load() or {}
    for scene in source_scenes.get("scenes", []):
        if not scene.get("id") or not scene.get("name"):
            result["conflicts"].append("Invalid saved scene")
        elif data.saved_scenes.get(scene["id"]):
            result["scenes_skipped"] += 1
        else:
            await data.saved_scenes.async_save_scene(scene)
            result["scenes"] += 1
    source = hass.config.path("custom_components", "scene_studio", "userdata", "custom")
    source_presets = os.path.join(source, "presets.json")
    dest_presets = os.path.join(CUSTOM_DIR, "presets.json")
    source_exists, dest_exists = await hass.async_add_executor_job(lambda: (os.path.exists(source_presets), os.path.exists(dest_presets)))
    if source_exists and dest_exists:
        result["conflicts"].append("custom presets: destination file exists; source presets were skipped")
    result["custom_files"] = await hass.async_add_executor_job(_copy_custom, source, CUSTOM_DIR, False)
    if result["custom_files"]:
        await async_reload_preset_data(hass)
    source_fx = await Store(hass, 2, "ha_lightfx.layouts").async_load() or {}
    current = data.effects.engine.to_storage()
    for key in ("layouts", "profiles", "groups"):
        entries = source_fx.get(key, {}) if source_fx.get("version") == 2 else (source_fx if key == "layouts" else {})
        for name, value in entries.items():
            if name in current[key] or (key == "layouts" and name.startswith("scene_")):
                result["conflicts"].append(f"{key}: {name}")
                continue
            current[key][name] = value
            result[key] += 1
    # Loading into a separate engine would discard active sessions; merge only imported data.
    imported_layouts = source_fx.get("layouts", {}) if source_fx.get("version") == 2 else source_fx
    for name, value in imported_layouts.items():
        if name in current["layouts"] and not data.effects.engine.get_layout(name) and not name.startswith("scene_"):
            data.effects.engine.from_storage({"version": 2, "layouts": {name: value}, "profiles": current["profiles"], "groups": current["groups"]})
    data.effects.engine._profiles = current["profiles"]
    data.effects.engine._groups = current["groups"]
    candidates = set()
    for scene in source_scenes.get("scenes", []):
        ids = scene.get("targets", {}).get("entity_id", [])
        candidates.update([ids] if isinstance(ids, str) else ids)
    for layout in imported_layouts.values():
        candidates.update(point.get("entity_id") for point in layout.get("lights", []) if point.get("entity_id"))
    result["missing_entities"] = sorted(entity_id for entity_id in candidates if not hass.states.get(entity_id))
    await data.effects.save()
    return result
