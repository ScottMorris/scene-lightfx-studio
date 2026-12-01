"""Light entities that expose RGB and brightness without physical devices."""
from homeassistant.components.light import (
    ATTR_BRIGHTNESS, ATTR_RGB_COLOR, ATTR_TRANSITION, ColorMode, LightEntity, LightEntityFeature,
)

BULBS = [
    *(f"Chandelier upper {n}" for n in range(1, 6)),
    *(f"Chandelier lower {n}" for n in range(1, 4)),
    *(f"Pendant {n}" for n in range(1, 4)),
    *(f"Wall wash {n}" for n in range(1, 5)),
    "Table lamp left", "Table lamp right",
]


async def async_setup_platform(hass, config, async_add_entities, discovery_info=None):
    async_add_entities([VirtualBulb(name) for name in BULBS])


class VirtualBulb(LightEntity):
    _attr_should_poll = False
    _attr_supported_color_modes = {ColorMode.RGB}
    _attr_color_mode = ColorMode.RGB
    _attr_supported_features = LightEntityFeature.TRANSITION
    _attr_is_on = False
    _attr_brightness = 180
    _attr_rgb_color = (255, 185, 100)
    _attr_icon = "mdi:lightbulb"

    def __init__(self, name):
        self._attr_name = f"Virtual {name}"
        self._attr_unique_id = "lightfx_virtual_" + name.lower().replace(" ", "_")
        self._attr_extra_state_attributes = {"transition_seconds": 0.3}

    async def async_turn_on(self, **kwargs):
        self._attr_is_on = True
        if ATTR_BRIGHTNESS in kwargs:
            self._attr_brightness = kwargs[ATTR_BRIGHTNESS]
        if ATTR_RGB_COLOR in kwargs:
            self._attr_rgb_color = tuple(kwargs[ATTR_RGB_COLOR])
        self._attr_extra_state_attributes = {"transition_seconds": kwargs.get(ATTR_TRANSITION, 0.3)}
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs):
        self._attr_is_on = False
        self._attr_extra_state_attributes = {"transition_seconds": kwargs.get(ATTR_TRANSITION, 0.3)}
        self.async_write_ha_state()
