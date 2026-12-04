Bstom 2D Workspace UI / Figma handoff v0.3

REFRESHED (UI ONLY):
- Approved soft pastel productivity-app layout with left project sidebar, center round-table illustration, and right inspector panel.
- 3 inspector tabs (Flow, Ideas, Notes), collapsed-panel screen, topic entry, agent selection, theme selection, idea library, profile, and history.
- Exactly the same crop of the user's approved 2D reference illustration is reused on all screens. The illustration is kept as a separate STATIC raster content image; no character redesign or Rive motion in this package.
- Text, buttons, containers, tabs, chips, and cards use individual editable shape/text operations in screens.json and code.js.

SCREENS (10):
01 brainstorm_open_flow
02 brainstorm_open_ideas
03 brainstorm_open_notes
04 brainstorm_closed
05 topic
06 agents
07 themes
08 ideas
09 profile
10 history

RECOMMENDED Figma import (native editable nodes):
1. Unzip this folder locally and open the Bstom Figma design in Figma Desktop.
2. Plugins > Development > Import plugin from manifest > choose manifest.json.
3. Run Bstom 2D Workspace UI v0.3. It creates a NEW PAGE containing 10 x 1600×900 frames with individual UI text and shapes, plus one raster illustration layer per applicable frame.
4. If Figma asks for a valid plugin ID, create a Figma development plugin, KEEP its Figma-generated manifest and ID and replace only code.js with this folder's code.js. Then run.
5. Alternatively drag the SVG files to Figma. Text may become outlined/vectorized upon direct SVG import, so prefer plugin if editable text is needed.

IMPORTANT:
- ChatGPT Figma MCP editing remains BLOCKED by Starter-plan tool rate limit. This package has NOT been written into your cloud Figma file.
- The illustration contains baked-in speech bubbles from the existing reference; they are placeholders. During Rive phase, remove/replace artwork with separate character sprites + HTML overlays.
- The 2D scene is a static visual reference, not a true compositable animation rig.
- Open/closed inspector and 3 tabs are separate static states in Figma. For running website, animate inspector width with ~250ms transition and grow center canvas.
- This handoff does not overwrite any of your existing Figma pages.
