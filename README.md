# Scene LightFX Studio

<p align="center">
  <img src="assets/hero.svg" alt="Scene LightFX Studio — create scenes and bring lights to life" width="100%">
</p>

[![CI](https://github.com/ScottMorris/scene-lightfx-studio/actions/workflows/ci.yml/badge.svg)](https://github.com/ScottMorris/scene-lightfx-studio/actions/workflows/ci.yml)

Scene LightFX Studio is a Home Assistant custom integration that combines the Scene Studio panel and scene features with the HA LightFX effect engine. It runs under its own `scene_lightfx_studio` domain and can be installed alongside either original integration.

## Features

- Scene Studio's room-based scenes, presets, editor, dashboard room card, dynamic scenes, music scenes, and time-of-day scenes.
- Nine ready-to-run presets in the **Dynamic Effects** category, including candlelight, firelight, rainbow, wave, breathe, sparkle, twinkle, disco, and rainbow chase.
- LightFX layouts with positioned lights and zones, plus rainbow, chase, breathe, strobe, theater chase, rainbow chase, disco, fire, candle, color cycle, sparkle, wave and twinkle.
- Disco Ball rotates synchronized reflections across fixture levels, in white by default or with one or two chosen colors; speed controls rotation and reflecting sides controls the number of reflections.
- A saved scene can run an effect on its targets with automatic positions or positions from a layout. The Effects tab can create and run layouts.
- Home Assistant actions for LightFX layouts, profiles, groups, sequences, preview, and starting and stopping effects. Effect events use the `scene_lightfx_studio` prefix.
- An administrator can use **Effects → Import from original integrations** to copy saved Scene Studio scenes and custom files, and HA LightFX layouts, profiles and groups. Existing data is left intact and conflicts are reported. If a custom presets file already exists in this integration, the imported file is skipped rather than merged. Scene entities created by the import have new entity IDs; existing automations are not rewritten.

## Try Disco Ball

1. In **Presets**, select a light or light group and choose **Dynamic Effects → Disco Ball**. The effect starts with three white reflections.
2. Choose **Save as scene** to adjust and keep its speed, one or two colors, direction, and **Reflecting sides** (1–8). You can also run and save an effect profile from the **Effects** tab.
3. For a fixture with multiple levels, arrange its bulbs left to right by X in a LightFX layout and give each level a distinct Y position. Select that layout in the scene editor. When the selected lights exactly match a layout, its positions are used automatically.

Rainbow Chaser follows the order of the lights in the layout. The [Virtual Light Lab](dev/bulb_emulator/README.md) can help visualize both effects in a local test instance.

## Install

Copy `custom_components/scene_lightfx_studio` into Home Assistant's `custom_components` directory, restart Home Assistant, then add **Scene LightFX Studio** under Settings → Devices & services. Home Assistant 2026.7 or newer is required. The integration serves its panel and room card automatically.

When running the originals alongside this integration, avoid having them control the same lights at the same time. Light ownership is coordinated inside this integration, but the original integrations run independently.

The scene editor’s Try button starts a temporary effect; stop it from the running strip. Advanced sequences, per-zone effects, and audio-reactive options are available through Home Assistant actions.

The effect engine can send frequent light updates. Choose a speed appropriate for your bulbs and network. Stopping an effect from the Effects tab restores the light states captured before the effect started.

## Development

Use Python 3.14, install the test dependencies with `pip install -r requirements-test.txt -c requirements-test-constraints.txt`, then run `pytest -q`. Run `npm ci`, `npm run lint`, and `npm run build` for the React panel. The built panel is included in the integration directory.

## Credits and licenses

This project is based on [Scene Studio](https://github.com/andrejem/scene-studio) and [Scene Presets](https://github.com/Hypfer/hass-scene_presets), licensed under Apache-2.0, and incorporates the effect engine and service code from [HA LightFX](https://github.com/rusty4444/ha-lightfx), licensed under MIT. See [LICENSE](LICENSE), [NOTICE](NOTICE), [LICENSE-HA-LIGHTFX](LICENSE-HA-LIGHTFX), and the [preset image credits](custom_components/scene_lightfx_studio/assets/CREDITS.md).
