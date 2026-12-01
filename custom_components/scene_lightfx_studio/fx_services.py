# Adapted from HA LightFX by rusty4444 (MIT): effect services.
import logging
import voluptuous as vol
import homeassistant.helpers.config_validation as cv
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from .fx_const import *
from .data import get_data
from .lightfx_engine import LightFXEngine

_LOGGER = logging.getLogger(__name__)

def _check_layout(ls, layout_id):
    if ls is None:
        _LOGGER.warning("Layout '%s' not found", layout_id)
    return ls is not None

def _release(hass, layout):
    from . import _detach_from_dynamic_scenes
    ids = [p.entity_id for p in layout.lights]
    data = get_data(hass)
    _detach_from_dynamic_scenes(hass, ids)
    data.optional_lights.forget_overlapping(ids, [])
    data.music_scenes.release_lights(ids)
    data.daytime.release_lights(ids)
    previous = data.effects.snapshots(ids)
    data.effects.release(ids)
    return previous

def _register_services(hass: HomeAssistant, engine: LightFXEngine) -> None:
    """Register all service calls."""

    async def _save(hass):
        await get_data(hass).effects.save()

    # ── create_layout ──────────────────────────────────────────────
    async def handle_create_layout(call: ServiceCall) -> dict | None:
        name = call.data[CONF_NAME]
        icon = call.data.get("icon")
        if name.lower().replace(" ", "_").startswith("scene_"):
            raise vol.Invalid("Names starting with scene_ are reserved")
        lid = engine.create_layout(name, icon)
        await _save(hass)
        if getattr(call, "return_response", False):
            return {"layout_id": lid}
        return None

    hass.services.async_register(
        DOMAIN, SERVICE_CREATE_LAYOUT, handle_create_layout,
        schema=vol.Schema({
            vol.Required(CONF_NAME): vol.All(cv.string, vol.Length(min=1)),
            vol.Optional("icon"): cv.string,
        }),
        supports_response=SupportsResponse.OPTIONAL,
    )

    # ── remove_layout ──────────────────────────────────────────────
    async def handle_remove_layout(call: ServiceCall) -> None:
        lid = call.data["layout_id"]
        engine.remove_layout(lid)
        await _save(hass)

    hass.services.async_register(
        DOMAIN, SERVICE_REMOVE_LAYOUT, handle_remove_layout,
        schema=vol.Schema({vol.Required("layout_id"): cv.string}),
    )

    # ── list_layouts ──────────────────────────────────────────────
    async def handle_list_layouts(call: ServiceCall) -> dict:
        return engine.list_layouts()
    hass.services.async_register(
        DOMAIN, SERVICE_LIST_LAYOUTS, handle_list_layouts,
        schema=vol.Schema({}),
        supports_response=SupportsResponse.ONLY,
    )

    # ── add_light ──────────────────────────────────────────────────
    async def handle_add_light(call: ServiceCall) -> dict | None:
        lid = call.data["layout_id"]
        ls = engine.get_layout(lid)
        if not _check_layout(ls, lid):
            if getattr(call, "return_response", False):
                return {"ok": False, "error": f"Layout '{lid}' not found"}
            return None
        entity_id = call.data["entity_id"]
        # Validate the light entity exists in HA
        if not hass.states.get(entity_id):
            msg = f"Light entity '{entity_id}' not found in Home Assistant"
            _LOGGER.warning(msg)
            if getattr(call, "return_response", False):
                return {"ok": False, "error": msg}
            return None
        engine.add_light(
            lid,
            entity_id,
            call.data["x"],
            call.data["y"],
            z=call.data.get("z", 0),
            zone=call.data.get("zone", "other"),
        )
        await _save(hass)
        if getattr(call, "return_response", False):
            return {"ok": True, "layout_id": lid, "entity_id": entity_id}
        return None

    hass.services.async_register(
        DOMAIN, SERVICE_ADD_LIGHT, handle_add_light,
        schema=vol.Schema({
            vol.Required("layout_id"): cv.string,
            vol.Required("entity_id"): cv.entity_id,
            vol.Required("x"): vol.All(vol.Coerce(int), vol.Range(0, 100)),
            vol.Required("y"): vol.All(vol.Coerce(int), vol.Range(0, 100)),
            vol.Optional("z", default=0): vol.All(vol.Coerce(int), vol.Range(0, 100)),
            vol.Optional("zone", default="other"): vol.In(
                ["ceiling", "wall", "accent", "floor", "other"]
            ),
        }),
        supports_response=SupportsResponse.OPTIONAL,
    )

    # ── remove_light ───────────────────────────────────────────────
    async def handle_remove_light(call: ServiceCall) -> dict | None:
        lid = call.data["layout_id"]
        ls = engine.get_layout(lid)
        if not _check_layout(ls, lid):
            if getattr(call, "return_response", False):
                return {"ok": False, "error": f"Layout '{lid}' not found"}
            return None
        removed = engine.remove_light(lid, call.data["entity_id"])
        if not removed and getattr(call, "return_response", False):
            return {"ok": False, "error": f"Light '{call.data['entity_id']}' not found in layout"}
        await _save(hass)
        if getattr(call, "return_response", False):
            return {"ok": True, "layout_id": lid}
        return None

    hass.services.async_register(
        DOMAIN, SERVICE_REMOVE_LIGHT, handle_remove_light,
        schema=vol.Schema({
            vol.Required("layout_id"): cv.string,
            vol.Required("entity_id"): cv.entity_id,
        }),
        supports_response=SupportsResponse.OPTIONAL,
    )

    # ── start_effect ──────────────────────────────────────────────
    _color_or_none = vol.Any(
        cv.color_hex,
        vol.All(
            cv.ensure_list,
            vol.Length(min=3, max=3),
            [vol.All(vol.Coerce(int), vol.Range(0, 255))],
        ),
        None,
    )

    async def handle_start_effect(call: ServiceCall) -> None:
        lid = call.data["layout_id"]
        ls = engine.get_layout(lid)
        if not _check_layout(ls, lid):
            return
        effect = call.data.get("effect", DEFAULT_EFFECT)
        color = _resolve_color(call.data.get("color"))
        color2 = _resolve_color(call.data.get("color2"))
        brightness = call.data.get("brightness", 50)
        speed = call.data.get("speed", DEFAULT_SPEED)
        transition = call.data.get("transition", DEFAULT_TRANSITION)
        direction = call.data.get("direction", "forward")
        audio_entity_id = call.data.get("audio_entity_id")
        effect_per_zone = call.data.get("effect_per_zone")

        previous = _release(hass, ls)
        engine.start_effect(lid, effect, color, color2, brightness, speed, transition,
                            direction=direction, audio_entity_id=audio_entity_id,
                            effect_per_zone=effect_per_zone, facets=call.data.get("facets", 3))
        ls.previous_states.update(previous)

    hass.services.async_register(
        DOMAIN, SERVICE_START_EFFECT, handle_start_effect,
        schema=vol.Schema({
            vol.Required("layout_id"): cv.string,
            vol.Optional("effect", default=DEFAULT_EFFECT): vol.In(EFFECTS),
            vol.Optional("color"): _color_or_none,
            vol.Optional("color2"): _color_or_none,
            vol.Optional("brightness", default=50): vol.All(
                vol.Coerce(int), vol.Range(0, 100)
            ),
            vol.Optional("speed", default=DEFAULT_SPEED): vol.All(
                vol.Coerce(int), vol.Range(1, 100)
            ),
            vol.Optional("transition", default=DEFAULT_TRANSITION): vol.All(
                vol.Coerce(float), vol.Range(0.1, 5.0)
            ),
            vol.Optional("direction", default="forward"): vol.In(
                ["forward", "reverse", "bounce"]
            ),
            vol.Optional("audio_entity_id"): cv.entity_id,
            vol.Optional("effect_per_zone"): dict,
            vol.Optional("facets"): vol.All(vol.Coerce(int), vol.Range(1, 8)),
        }),
    )


    # ── create_profile ─────────────────────────────────────────────
    async def handle_create_profile(call: ServiceCall) -> None:
        engine.create_profile(call.data["name"], call.data.get("config", {}))
        await _save(hass)
    hass.services.async_register(
        DOMAIN, SERVICE_CREATE_PROFILE, handle_create_profile,
        schema=vol.Schema({
            vol.Required("name"): cv.string,
            vol.Optional("config", default={}): dict,
        }),
    )

    # ── delete_profile ─────────────────────────────────────────────
    async def handle_delete_profile(call: ServiceCall) -> None:
        engine.delete_profile(call.data["profile_id"])
        await _save(hass)
    hass.services.async_register(
        DOMAIN, SERVICE_DELETE_PROFILE, handle_delete_profile,
        schema=vol.Schema({vol.Required("profile_id"): cv.string}),
    )

    # ── list_profiles ──────────────────────────────────────────────
    async def handle_list_profiles(call: ServiceCall) -> dict:
        return engine.list_profiles()
    hass.services.async_register(
        DOMAIN, SERVICE_LIST_PROFILES, handle_list_profiles,
        schema=vol.Schema({}),
        supports_response=SupportsResponse.ONLY,
    )

    # ── create_group ───────────────────────────────────────────────
    async def handle_create_group(call: ServiceCall) -> None:
        engine.create_group(call.data["group_id"], call.data["layout_ids"])
        await _save(hass)
    hass.services.async_register(
        DOMAIN, SERVICE_CREATE_GROUP, handle_create_group,
        schema=vol.Schema({
            vol.Required("group_id"): cv.string,
            vol.Required("layout_ids"): vol.All(cv.ensure_list, [cv.string]),
        }),
    )

    # ── delete_group ───────────────────────────────────────────────
    async def handle_delete_group(call: ServiceCall) -> None:
        engine.delete_group(call.data["group_id"])
        await _save(hass)
    hass.services.async_register(
        DOMAIN, SERVICE_DELETE_GROUP, handle_delete_group,
        schema=vol.Schema({vol.Required("group_id"): cv.string}),
    )

    # ── list_groups ──────────────────────────────────────────────────
    async def handle_list_groups(call: ServiceCall) -> dict:
        return engine.list_groups()
    hass.services.async_register(
        DOMAIN, SERVICE_LIST_GROUPS, handle_list_groups,
        schema=vol.Schema({}),
        supports_response=SupportsResponse.ONLY,
    )

    # ── start_sequence ─────────────────────────────────────────────
    async def handle_start_sequence(call: ServiceCall) -> None:
        lid = call.data["layout_id"]
        ls = engine.get_layout(lid)
        if not _check_layout(ls, lid):
            return
        previous = _release(hass, ls)
        engine.start_effect(
            lid, call.data.get("effect", "rainbow"),
            sequence=call.data.get("sequence", []),
            brightness=call.data.get("brightness", 50),
        )
        ls.previous_states.update(previous)
    hass.services.async_register(
        DOMAIN, SERVICE_START_SEQUENCE, handle_start_sequence,
        schema=vol.Schema({
            vol.Required("layout_id"): cv.string,
            vol.Optional("effect", default="rainbow"): vol.In(EFFECTS),
            vol.Optional("brightness", default=50): vol.All(vol.Coerce(int), vol.Range(0, 100)),
            vol.Required("sequence"): vol.All(cv.ensure_list, [{
                vol.Required("effect"): vol.In(EFFECTS),
                vol.Required("duration_seconds"): vol.All(vol.Coerce(int), vol.Range(1, 3600)),
                vol.Optional("color"): _color_or_none,
                vol.Optional("color2"): _color_or_none,
                vol.Optional("brightness"): vol.All(vol.Coerce(int), vol.Range(0, 100)),
                vol.Optional("speed"): vol.All(vol.Coerce(int), vol.Range(1, 100)),
                vol.Optional("direction"): vol.In(["forward", "reverse", "bounce"]),
                vol.Optional("facets"): vol.All(vol.Coerce(int), vol.Range(1, 8)),
            }]),
        }),
    )

    # ── start_layout_group ─────────────────────────────────────────
    async def handle_start_layout_group(call: ServiceCall) -> None:
        group_id = call.data["group_id"]
        layout_ids = engine.get_group(group_id)
        if not layout_ids:
            _LOGGER.warning("Layout group '%s' not found", group_id)
            return
        effect = call.data.get("effect", DEFAULT_EFFECT)
        color = _resolve_color(call.data.get("color"))
        color2 = _resolve_color(call.data.get("color2"))
        brightness = call.data.get("brightness", 50)
        speed = call.data.get("speed", DEFAULT_SPEED)
        transition = call.data.get("transition", DEFAULT_TRANSITION)
        direction = call.data.get("direction", "forward")
        for lid in layout_ids:
            try:
                if engine.get_layout(lid) is None:
                    continue
                previous = _release(hass, engine.get_layout(lid))
                engine.start_effect(lid, effect=effect, color=color, color2=color2,
                                    brightness=brightness, speed=speed,
                                    transition=transition, direction=direction, facets=call.data.get("facets", 3))
            except ValueError:
                _LOGGER.warning(
                    "Skipping missing layout '%s' in layout group '%s'", lid, group_id
                )
    hass.services.async_register(
        DOMAIN, SERVICE_START_LAYOUT_GROUP, handle_start_layout_group,
        schema=vol.Schema({
            vol.Required("group_id"): cv.string,
            vol.Optional("effect", default=DEFAULT_EFFECT): vol.In(EFFECTS),
            vol.Optional("color"): _color_or_none,
            vol.Optional("color2"): _color_or_none,
            vol.Optional("brightness", default=50): vol.All(vol.Coerce(int), vol.Range(0, 100)),
            vol.Optional("speed", default=DEFAULT_SPEED): vol.All(vol.Coerce(int), vol.Range(1, 100)),
            vol.Optional("transition", default=DEFAULT_TRANSITION): vol.All(vol.Coerce(float), vol.Range(0.1, 5.0)),
            vol.Optional("direction", default="forward"): vol.In(["forward", "reverse", "bounce"]),
            vol.Optional("facets"): vol.All(vol.Coerce(int), vol.Range(1, 8)),
        }),
    )

    # ── preview_effect ─────────────────────────────────────────────
    async def handle_preview_effect(call: ServiceCall) -> dict | None:
        if getattr(call, "return_response", False):
            lid = call.data["layout_id"]
            effect = call.data.get("effect", DEFAULT_EFFECT)
            try:
                return engine.compute_frame_one(lid, effect, call.data.get("params"))
            except ValueError as err:
                _LOGGER.warning("Preview effect failed: %s", err)
                return None
        return None
    hass.services.async_register(
        DOMAIN, SERVICE_PREVIEW_EFFECT, handle_preview_effect,
        schema=vol.Schema({
            vol.Required("layout_id"): cv.string,
            vol.Optional("effect", default=DEFAULT_EFFECT): vol.In(EFFECTS),
            vol.Optional("params"): dict,
        }),
        supports_response=SupportsResponse.OPTIONAL,
    )
    # ── stop_effect ────────────────────────────────────────────────
    async def handle_stop_effect(call: ServiceCall) -> None:
        lid = call.data["layout_id"]
        ls = engine.get_layout(lid)
        if not _check_layout(ls, lid):
            return
        restore = call.data.get("restore_previous", True)
        engine.stop_effect(lid, restore=restore)

    hass.services.async_register(
        DOMAIN, SERVICE_STOP_EFFECT, handle_stop_effect,
        schema=vol.Schema({
            vol.Required("layout_id"): cv.string,
            vol.Optional("restore_previous", default=True): cv.boolean,
        }),
    )


def _resolve_color(color):
    """Convert hex string or list to (R,G,B) tuple."""
    if color is None:
        return None
    if isinstance(color, str):
        color = color.lstrip("#")
        if len(color) == 3:
            color = "".join(c * 2 for c in color)
        return tuple(int(color[i : i + 2], 16) for i in (0, 2, 4))
    if isinstance(color, (list, tuple)) and len(color) >= 3:
        return tuple(int(c) for c in color[:3])
    return None
