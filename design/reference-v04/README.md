# Bstom / Componentized Figma handoff v0.4

## Audit of v0.3
`code.js` contained **no** `figma.createComponent` / `.createInstance`; buttons and tabs were just separate painted rectangles and text nodes. The central table and background were an image fill (`scene_approved_reference.jpg`), not separated. v0.3 is editable as low-level shapes but not reusable as components.

## Changes in v0.4
- **12 actual UI master components**: primary/secondary buttons, active/inactive tabs, chip, composer/topic input, navigation rows, surface/idea cards, speech bubble. Label text can be edited in component instances.
- **10 individual scene masters**: background, chairs, mint/lavender/peach agents, table, props, front chair, user, and `Scene/Composed` containing instances of those masters. All scene art is **vector geometry**, no flat screenshot.
- 10 original v0.3 screens, with the old static scene image replaced by editable vector scene; some shared UI elements auto-converted into master instances. Unique icons, copy, lines, large cards remain direct editable shapes/text.
- `scene_assets/*.svg` independent files for future updates in Figma or direct browser use.

## Important limitation
The scene artwork in v0.4 is an **original simplified vector reconstruction**. It is not an exact automatic extraction of characters and furniture from the original pastel reference picture. The original merged 2D illustration could not be non-destructively separated into real native vectors. This version prioritizes editability and composability, but may require visual polish. It is NOT a Rive rig.

## Figma import steps
1. Open your Figma Design file in **Figma Desktop**.
2. Plugins > Development > Import plugin from manifest, choose this folder's `manifest.json`.
3. If Figma rejects the example plugin ID, create a blank development plugin with Figma to get a real manifest ID, then replace ONLY its generated `code.js` with this folder's `code.js`.
4. Run the development plugin. It creates a new page `Bstom / 04 Componentized UI + Scene`, 10 frames, and reusable component masters on the right.
5. In a screen, find an `INSTANCE /` layer to edit a button label; double-click the `SCENE /` composed instance to see separate nested scene instances or detach the instance to adjust pieces independently.
6. For **exact** positioning of character parts and Rive animations, the individual vector character components will need to be refactored into bone-ready independent body/arm/face layers inside Rive.

## Known limitations
- Figma Cloud MCP was rate-limited; files have **not** yet been uploaded or verified running in Figma.
- v0.4 adapts v0.3's primitives and places reusable component instances in many positions; remaining unique layout shapes and content text are editable native nodes but not all are auto-layout containers.
- Screen state changes are visually represented but **not interactive prototypes** inside Figma; actual web UI should implement panel width transitions.
