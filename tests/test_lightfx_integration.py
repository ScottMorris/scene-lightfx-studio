"""Exercise the LightFX integration through its Home Assistant interfaces."""
from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.helpers.storage import Store

from .test_custom_presets import setup, userdata, ws, runtime  # noqa: F401
from custom_components.scene_lightfx_studio.effects import Effects


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


@pytest.mark.parametrize("speed", [10, 25, 50, 75, 100])
@pytest.mark.parametrize("direction,expected", [
    ("forward", [0, 1, 2, 3, 4, 0, 1, 2, 3]),
    ("reverse", [0, 4, 3, 2, 1, 0, 4, 3, 2]),
    ("bounce", [0, 1, 2, 3, 4, 3, 2, 1, 0]),
])
def test_chase_visits_each_light_in_order(speed, direction, expected):
    engine = Effects(MagicMock()).engine
    lid = engine.create_layout("Room")
    for i in range(5):
        engine.add_light(lid, f"light.lamp_{i}", i * 20, 50)
    layout = engine.get_layout(lid)
    layout.current_params = {
        "brightness": 100, "speed": speed, "transition": 0,
        "color": (255, 0, 0), "color2": (0, 0, 0), "direction": direction,
    }
    actual = []
    for tick in range(len(expected)):
        frame = engine._compute_frame("chase", layout, tick)
        lit = [entity for entity, state in frame.items() if state["brightness"] > 0]
        assert len(lit) == 1
        actual.append(int(lit[0].rsplit("_", 1)[1]))
    assert actual == expected


def test_candle_frame_and_partial_release_preserve_layout():
    effects = Effects(MagicMock())
    engine = effects.engine
    lid = engine.create_layout("Room")
    engine.add_light(lid, "light.a", 0, 50)
    engine.add_light(lid, "light.b", 100, 50)
    layout = engine.get_layout(lid)
    layout.running = True
    layout._released_lights = set()
    layout.previous_states = {"light.a": {}, "light.b": {}}
    layout.current_params = {"brightness": 100, "speed": 50, "transition": 0.5, "color": (255, 120, 30), "color2": (0, 0, 0)}
    frame = engine._compute_frame("candle", layout, 0)
    assert set(frame) == {"light.a", "light.b"}
    assert all(82 <= light["brightness"] <= 100 for light in frame.values())
    effects.release(["light.a"])
    assert layout.running and layout._released_lights == {"light.a"}
    assert [p.entity_id for p in layout.lights] == ["light.a", "light.b"]


async def test_import_is_non_destructive_and_repeatable(hass, hass_ws_client, monkeypatch, userdata):
    await Store(hass, 1, "scene_studio.saved_scenes").async_save({"scenes": [{"id": "old", "name": "Old", "preset_id": "p", "targets": {"entity_id": ["light.a"]}}]})
    old_fx = {"version": 2, "layouts": {"room": {"name": "Room", "lights": [{"entity_id": "light.a", "x": 0, "y": 50}]}}, "profiles": {"warm": {"name": "Warm", "config": {"effect": "fire"}}}, "groups": {"all": ["room"]}}
    await Store(hass, 2, "ha_lightfx.layouts").async_save(old_fx)
    await setup(hass, monkeypatch)
    client = await hass_ws_client(hass)
    first = await ws(client, {"type": "scene_lightfx_studio/import_originals"})
    assert first["success"], first
    assert first["result"]["scenes"] == first["result"]["layouts"] == 1
    assert runtime(hass).effects.engine.get_layout("room") is not None
    assert (await Store(hass, 2, "ha_lightfx.layouts").async_load()) == old_fx
    second = await ws(client, {"type": "scene_lightfx_studio/import_originals"})
    assert second["success"] and second["result"]["scenes"] == second["result"]["layouts"] == 0
    assert "layouts: room" in second["result"]["conflicts"]


async def test_effect_scene_can_be_saved_and_activated(hass, monkeypatch, userdata):
    await setup(hass, monkeypatch)
    hass.states.async_set("light.a", "on", {"brightness": 100, "supported_color_modes": ["rgb"], "color_mode": "rgb"})
    result = await hass.services.async_call("scene_lightfx_studio", "save_scene", {"name": "Candle", "preset_id": "p", "targets": {"entity_id": ["light.a"]}, "lightfx": {"effect": "candle", "color": [255, 130, 40], "brightness": 40, "speed": 20}}, blocking=True, return_response=True)
    scene_id = result["scene"]["id"]
    await hass.services.async_call("scene_lightfx_studio", "activate_saved_scene", {"id": scene_id}, blocking=True)
    layout = runtime(hass).effects.engine.get_layout(f"scene_{scene_id}")
    assert layout.running and layout.current_effect == "candle"
    await runtime(hass).effects.shutdown()


async def test_preview_replacement_keeps_original_snapshot(hass, monkeypatch, userdata):
    await setup(hass, monkeypatch)
    hass.states.async_set("light.a", "on", {"brightness": 37, "supported_color_modes": ["rgb"], "color_mode": "rgb"})
    payload = {"name": "Preview", "preset_id": "p", "targets": {"entity_id": ["light.a"]}, "lightfx": {"effect": "candle"}}
    await hass.services.async_call("scene_lightfx_studio", "preview_lightfx_scene", payload, blocking=True)
    hass.states.async_set("light.a", "on", {"brightness": 90, "supported_color_modes": ["rgb"], "color_mode": "rgb"})
    payload["lightfx"]["effect"] = "fire"
    await hass.services.async_call("scene_lightfx_studio", "preview_lightfx_scene", payload, blocking=True)
    layout = runtime(hass).effects.engine.get_layout("scene_preview")
    assert layout.current_effect == "fire"
    assert layout.previous_states["light.a"]["attributes"]["brightness"] == 37
    await runtime(hass).effects.shutdown()


async def test_effect_api_uses_new_runtime_after_reload(hass, hass_ws_client, monkeypatch, userdata):
    import custom_components.scene_lightfx_studio as integration
    async def no_view(hass):
        return None
    monkeypatch.setattr(integration, "async_remove_view", no_view)
    await setup(hass, monkeypatch)
    entry = hass.config_entries.async_entries("scene_lightfx_studio")[0]
    previous = runtime(hass).effects
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert runtime(hass).effects is not previous
    client = await hass_ws_client(hass)
    result = await ws(client, {"type": "scene_lightfx_studio/effect_action", "action": "create_layout", "data": {"name": "Reloaded"}})
    assert result["success"], result
    assert runtime(hass).effects.engine.get_layout("reloaded") is not None


async def test_lightfx_automation_actions(hass, monkeypatch, userdata):
    await setup(hass, monkeypatch)
    hass.states.async_set("light.a", "on", {"brightness": 60, "supported_color_modes": ["rgb"], "color_mode": "rgb"})
    result = await hass.services.async_call("scene_lightfx_studio", "create_layout", {"name": "Room"}, blocking=True, return_response=True)
    assert result["layout_id"] == "room"
    await hass.services.async_call("scene_lightfx_studio", "add_light", {"layout_id": "room", "entity_id": "light.a", "x": 10, "y": 20}, blocking=True)
    await hass.services.async_call("scene_lightfx_studio", "start_effect", {"layout_id": "room", "effect": "candle"}, blocking=True)
    layout = runtime(hass).effects.engine.get_layout("room")
    assert layout.running and layout.current_params["color"] == (255, 157, 50)
    await runtime(hass).effects.shutdown()


async def test_effect_preset_uses_matching_layout_positions(hass, monkeypatch, userdata):
    await setup(hass, monkeypatch)
    runtime_data = runtime(hass)
    for entity_id in ("light.a", "light.b"):
        hass.states.async_set(entity_id, "on", {"brightness": 100, "supported_color_modes": ["rgb"], "color_mode": "rgb"})
    hass.states.async_set("light.fixture", "on", {"entity_id": ["light.a", "light.b"]})
    engine = runtime_data.effects.engine
    engine.create_layout("Fixture")
    engine.add_light("fixture", "light.b", 88, 76, zone="accent")
    engine.add_light("fixture", "light.a", 12, 24, zone="ceiling")
    preset = next(p for p in userdata.PRESET_DATA["presets"] if p["name"] == "Candlelight")
    await hass.services.async_call("scene_lightfx_studio", "preview_lightfx_scene", {
        "name": preset["name"], "preset_id": preset["id"], "targets": {"entity_id": ["light.fixture"]}, "lightfx": preset["lightfx"]
    }, blocking=True)
    layout = engine.get_layout("scene_preview")
    assert layout.current_effect == "candle"
    assert [p.entity_id for p in layout.lights] == ["light.b", "light.a"]
    assert {(p.entity_id, p.x, p.y, p.zone) for p in layout.lights} == {
        ("light.a", 12, 24, "ceiling"), ("light.b", 88, 76, "accent")}
    await runtime_data.effects.shutdown()


def test_rainbow_chase_moves_colored_trail_and_reverses():
    effects = Effects(MagicMock())
    engine = effects.engine
    lid = engine.create_layout("Chase")
    for i in range(8):
        engine.add_light(lid, f"light.bulb_{i}", i * 10, 50)
    layout = engine.get_layout(lid)
    layout.current_params = {"brightness": 200, "speed": 25, "transition": 0.2, "color": (255, 0, 0), "color2": (0, 0, 255)}
    first = engine._compute_frame("rainbow_chase", layout, 0)
    forward = engine._compute_frame("rainbow_chase", layout, 1)
    assert first["light.bulb_0"]["brightness"] == 200
    assert forward["light.bulb_1"]["brightness"] == 200
    assert len({tuple(first[f"light.bulb_{i}"]["rgb_color"]) for i in range(3)}) == 3
    assert first["light.bulb_4"]["brightness"] < first["light.bulb_2"]["brightness"]
    layout.current_params["direction"] = "reverse"
    reverse = engine._compute_frame("rainbow_chase", layout, 1)
    assert reverse["light.bulb_7"]["brightness"] == 200


def test_disco_rotates_two_levels_together_with_white_by_default():
    effects = Effects(MagicMock())
    engine = effects.engine
    lid = engine.create_layout("Chandelier")
    for i in range(5):
        engine.add_light(lid, f"light.upper_{i}", i * 25, 20)
    for i in range(3):
        engine.add_light(lid, f"light.lower_{i}", 25 + i * 25, 80)
    layout = engine.get_layout(lid)
    first = engine.compute_frame_one(lid, "disco", {"brightness": 200, "speed": 25})
    assert all(tuple(light["rgb_color"]) == (255, 255, 255) for light in first.values())
    assert first["light.upper_0"]["brightness"] == first["light.lower_0"]["brightness"] == 200
    assert all(0 <= light["brightness"] <= 200 for light in first.values())
    assert sum(light["brightness"] > 80 for light in first.values()) > 2

    layout.current_params = {"brightness": 200, "speed": 25, "transition": 0.5,
                             "color": (255, 0, 0), "color2": (0, 0, 255), "facets": 1}
    forward = engine._compute_frame("disco", layout, 4)
    assert forward["light.upper_0"]["brightness"] == forward["light.lower_0"]["brightness"]
    assert forward["light.upper_1"]["brightness"] > forward["light.upper_4"]["brightness"]
    layout.current_params["facets"] = 3
    multiple = engine._compute_frame("disco", layout, 4)
    assert multiple != forward
    assert len({tuple(light["rgb_color"]) for light in multiple.values()}) > 1
    layout.current_params["facets"] = 1
    layout.current_params["direction"] = "reverse"
    reverse = engine._compute_frame("disco", layout, 4)
    assert reverse["light.upper_4"]["brightness"] > reverse["light.upper_1"]["brightness"]
    layout.current_params["direction"] = "forward"
    layout.current_params["speed"] = 50
    faster = engine._compute_frame("disco", layout, 4)
    assert faster != forward


async def test_disco_service_defaults_to_white(hass, monkeypatch, userdata):
    await setup(hass, monkeypatch)
    hass.states.async_set("light.a", "on", {"brightness": 100, "supported_color_modes": ["rgb"], "color_mode": "rgb"})
    await hass.services.async_call("scene_lightfx_studio", "create_layout", {"name": "Disco"}, blocking=True)
    await hass.services.async_call("scene_lightfx_studio", "add_light", {"layout_id": "disco", "entity_id": "light.a", "x": 50, "y": 50}, blocking=True)
    await hass.services.async_call("scene_lightfx_studio", "start_effect", {"layout_id": "disco", "effect": "disco"}, blocking=True)
    params = runtime(hass).effects.engine.get_layout("disco").current_params
    assert params["color"] == params["color2"] == (255, 255, 255)
    await runtime(hass).effects.shutdown()


async def test_enhanced_effects_are_available_to_services_and_scenes(hass, monkeypatch, userdata):
    await setup(hass, monkeypatch)
    hass.states.async_set("light.a", "on", {"brightness": 100, "supported_color_modes": ["rgb"], "color_mode": "rgb"})
    for effect in ("disco", "rainbow_chase"):
        result = await hass.services.async_call("scene_lightfx_studio", "save_scene", {
            "name": effect, "preset_id": "p", "targets": {"entity_id": ["light.a"]}, "lightfx": {"effect": effect}
        }, blocking=True, return_response=True)
        await hass.services.async_call("scene_lightfx_studio", "activate_saved_scene", {"id": result["scene"]["id"]}, blocking=True)
        assert runtime(hass).effects.engine.get_layout(f"scene_{result['scene']['id']}").current_effect == effect
    await runtime(hass).effects.shutdown()


@pytest.mark.parametrize("speed", [10, 25, 50, 75, 100])
@pytest.mark.parametrize("direction,expected", [
    ("forward", [0, 1, 2, 3, 4, 0, 1]),
    ("reverse", [0, 4, 3, 2, 1, 0, 4]),
    ("bounce", [0, 1, 2, 3, 4, 3, 2]),
])
def test_rainbow_chase_visits_each_light_at_every_speed(speed, direction, expected):
    engine = Effects(MagicMock()).engine
    lid = engine.create_layout("Rainbow")
    for i in range(5):
        engine.add_light(lid, f"light.lamp_{i}", i * 20, 50)
    layout = engine.get_layout(lid)
    layout.current_params = {"brightness": 100, "speed": speed, "transition": 0,
                             "color": (255, 0, 0), "color2": (0, 0, 0), "direction": direction}
    actual = []
    for tick in range(len(expected)):
        frame = engine._compute_frame("rainbow_chase", layout, tick)
        actual.append(int(max(frame, key=lambda entity: frame[entity]["brightness"]).rsplit("_", 1)[1]))
    assert actual == expected


async def test_disco_sides_persist_and_start_from_saved_scene(hass, monkeypatch, userdata):
    await setup(hass, monkeypatch)
    hass.states.async_set("light.a", "on", {"brightness": 100, "supported_color_modes": ["rgb"], "color_mode": "rgb"})
    result = await hass.services.async_call("scene_lightfx_studio", "save_scene", {
        "name": "Many sides", "preset_id": "p", "targets": {"entity_id": ["light.a"]},
        "lightfx": {"effect": "disco", "facets": 5}
    }, blocking=True, return_response=True)
    assert result["scene"]["lightfx"]["facets"] == 5
    scene_id = result["scene"]["id"]
    await hass.services.async_call("scene_lightfx_studio", "activate_saved_scene", {"id": scene_id}, blocking=True)
    assert runtime(hass).effects.engine.get_layout(f"scene_{scene_id}").current_params["facets"] == 5
    await runtime(hass).effects.shutdown()
