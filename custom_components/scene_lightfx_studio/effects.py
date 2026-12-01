"""LightFX runtime and its isolated Home Assistant API.

The effect engine is adapted from HA LightFX by rusty4444 (MIT).
"""
import asyncio

import voluptuous as vol
from homeassistant.components import websocket_api
import homeassistant.helpers.config_validation as cv
from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .fx_const import EFFECTS
from .lightfx_engine import LightFXEngine



class Effects:
    def __init__(self, hass):
        self.hass = hass
        self.engine = LightFXEngine(hass, hass.services.async_call)
        self.store = Store(hass, 2, f"{DOMAIN}.lightfx")

    async def load(self):
        data = await self.store.async_load()
        if data:
            self.engine.from_storage(data)

    async def save(self):
        # Temporary scene layouts are rebuilt from scene targets on activation.
        data = self.engine.to_storage()
        data["layouts"] = {k: v for k, v in data.get("layouts", {}).items() if not k.startswith("scene_")}
        await self.store.async_save(data)

    def snapshots(self, lights):
        ids = set(lights)
        return {entity_id: state for layout in self.engine._layouts.values() if layout.running
                for entity_id, state in layout.previous_states.items() if entity_id in ids}

    def release(self, lights):
        ids = set(lights)
        for lid, layout in list(self.engine._layouts.items()):
            if not layout.running:
                continue
            active = [p.entity_id for p in layout.lights if p.entity_id not in getattr(layout, "_released_lights", set())]
            leaving = [entity_id for entity_id in active if entity_id in ids]
            if not leaving:
                continue
            if len(leaving) == len(active):
                self.engine.stop_effect(lid, restore=False)
                layout.previous_states = {}
            else:
                for entity_id in leaving:
                    layout._released_lights.add(entity_id)
                    layout.previous_states.pop(entity_id, None)

    def start_scene(self, scene_id, lights, config):
        previous = self.snapshots(lights)
        self.release(lights)
        reference = self.engine.get_layout(config.get("layout_id", ""))
        if reference is None and not config.get("layout_id"):
            # Reuse positions when the selected target exactly matches a saved layout.
            for key, candidate in sorted(self.engine._layouts.items()):
                if not key.startswith("scene_") and {p.entity_id for p in candidate.lights} == set(lights):
                    reference = candidate
                    break
        positions = {p.entity_id: p for p in reference.lights} if reference else {}
        lid = f"scene_{scene_id}"
        if self.engine.get_layout(lid):
            self.engine.remove_layout(lid)
        self.engine.create_layout(lid)
        light_ids = set(lights)
        ordered = [p.entity_id for p in reference.lights if p.entity_id in light_ids] if reference else []
        ordered.extend(sorted(light_ids - set(ordered)))
        for i, entity_id in enumerate(ordered):
            point = positions.get(entity_id)
            self.engine.add_light(lid, entity_id, point.x if point else i * 100 / max(1, len(lights) - 1), point.y if point else 50, point.z if point else 0, point.zone if point else "other")
        options = {k: config[k] for k in ("color", "color2", "brightness", "speed", "transition", "direction", "audio_entity_id", "effect_per_zone", "sequence", "facets") if k in config}
        self.engine.start_effect(lid, config.get("effect", "fire"), **options)
        self.engine.get_layout(lid).previous_states.update(previous)

    async def shutdown(self):
        tasks = [layout.task for layout in self.engine._layouts.values() if layout.task and not layout.task.done()]
        for lid in list(self.engine._layouts):
            self.engine.stop_effect(lid, restore=False)
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)


def register_api(hass):
    from .data import get_data
    if hass.data.get(f"{DOMAIN}_effects_registered"):
        return
    hass.data[f"{DOMAIN}_effects_registered"] = True
    @websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/effects"})
    @websocket_api.async_response
    async def get_effects(hass, connection, msg):
        effects = get_data(hass).effects
        connection.send_result(msg["id"], {"effects": EFFECTS, "layouts": effects.engine.to_storage().get("layouts", {}), "running": effects.engine.list_layouts(), "profiles": effects.engine.list_profiles(), "groups": effects.engine.list_groups()})

    @websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/effect_action", vol.Required("action"): str, vol.Optional("data", default={}): dict})
    @websocket_api.require_admin
    @websocket_api.async_response
    async def effect_action(hass, connection, msg):
        effects = get_data(hass).effects
        action, data = msg["action"], msg["data"]
        engine = effects.engine
        try:
            if action == "create_layout":
                name = data["name"].strip()
                if not name or name.lower().replace(" ", "_").startswith("scene_"):
                    raise ValueError("Layout name is empty or reserved")
                result = engine.create_layout(name)
            elif action == "remove_layout":
                result = engine.remove_layout(data["layout_id"])
            elif action == "add_light":
                entity_id = cv.entity_id(data["entity_id"])
                if not entity_id.startswith("light.") or engine.get_layout(data["layout_id"]) is None:
                    raise ValueError("Choose an existing layout and light")
                coordinate = vol.All(vol.Coerce(float), vol.Range(min=0, max=100))
                zone = vol.In(("other", "ceiling", "wall", "accent", "floor"))(data.get("zone", "other"))
                engine.add_light(data["layout_id"], entity_id, coordinate(data.get("x", 50)), coordinate(data.get("y", 50)), coordinate(data.get("z", 0)), zone)
                result = True
            elif action == "remove_light":
                result = engine.remove_light(data["layout_id"], data["entity_id"])
            elif action == "start":
                lid = data["layout_id"]
                layout = engine.get_layout(lid)
                if layout is None or not layout.lights or data.get("effect") not in EFFECTS:
                    raise ValueError("Choose a valid layout with lights and an effect")
                options = {k: data[k] for k in ("color", "color2", "brightness", "speed", "transition", "direction", "audio_entity_id", "effect_per_zone", "sequence", "facets") if k in data}
                if "brightness" in options:
                    options["brightness"] = vol.All(vol.Coerce(int), vol.Range(min=0, max=100))(options["brightness"])
                if "speed" in options:
                    options["speed"] = vol.All(vol.Coerce(int), vol.Range(min=1, max=100))(options["speed"])
                if "facets" in options:
                    options["facets"] = vol.All(vol.Coerce(int), vol.Range(min=1, max=8))(options["facets"])
                for key in ("color", "color2"):
                    if key in options:
                        options[key] = vol.All([vol.All(vol.Coerce(int), vol.Range(min=0, max=255))], vol.Length(min=3, max=3))(options[key])
                ids = [p.entity_id for p in layout.lights]
                previous = effects.snapshots(ids)
                from . import _detach_from_dynamic_scenes
                data_runtime = get_data(hass)
                _detach_from_dynamic_scenes(hass, ids)
                data_runtime.optional_lights.forget_overlapping(ids, [])
                data_runtime.music_scenes.release_lights(ids)
                data_runtime.daytime.release_lights(ids)
                effects.release(ids)
                engine.start_effect(lid, data["effect"], **options)
                layout.previous_states.update(previous)
                result = True
            elif action == "stop":
                engine.stop_effect(data["layout_id"], restore=data.get("restore", True))
                result = True
            else:
                raise ValueError("Unknown effect action")
            if action in ("create_layout", "remove_layout", "add_light", "remove_light"):
                await effects.save()
            connection.send_result(msg["id"], result)
        except (KeyError, ValueError, TypeError, vol.Invalid) as err:
            connection.send_error(msg["id"], "invalid_effect_request", str(err))

    @websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/import_originals"})
    @websocket_api.require_admin
    @websocket_api.async_response
    async def import_originals(hass, connection, msg):
        from .import_originals import import_originals as do_import
        try:
            result = await do_import(hass, get_data(hass))
            connection.send_result(msg["id"], result)
        except (OSError, ValueError, TypeError) as err:
            connection.send_error(msg["id"], "import_failed", str(err))

    websocket_api.async_register_command(hass, import_originals)
    websocket_api.async_register_command(hass, get_effects)
    websocket_api.async_register_command(hass, effect_action)
