# Virtual Light Lab

The test-only viewer follows the `lightfx_virtual` entities through Home Assistant's WebSocket API. Open `/local/bulb-emulator/index.html` on the same Home Assistant origin after signing in. Open Scene LightFX Studio in another tab and start an effect on the matching virtual layout.

The local test instance currently installs `dev/lightfx_virtual` in `/config/custom_components/lightfx_virtual`, serves `index.html` from `/config/www/bulb-emulator/`, and enables the lights in `configuration.yaml`:

```yaml
light:
  - platform: lightfx_virtual
```

The local test configuration also includes the four Home Assistant light groups in [groups.yaml](../lightfx_virtual/groups.yaml). Add those entries under `light:` to recreate the single-target fixture groups.

To recreate the layouts, add the named virtual lights to layouts named Virtual chandelier, Virtual pendants, Virtual wall wash and Virtual table lamps. The chandelier has five upper bulbs and three lower bulbs; the test instance positions the upper bulbs across the top and the lower bulbs across the bottom. The browser uses Home Assistant's signed-in session; it does not store a separate password.

This is a visual simulator, not a physical simulation of a specific bulb's dimming or color response. The `/tmp` Home Assistant test configuration can be cleared by the operating system.
