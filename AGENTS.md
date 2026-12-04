# Bstom development

This directory is the primary Bstom project. Make future implementation changes here. The earlier Documents/Codex export is a snapshot, not the active project.

- Preserve the approved white background, round table, mint/purple/peach capsule friends and the white user in front. The approved scene asset is independent of the character-lab 3D drafts.
- The Python application is in `bstom/`; browser screens are in `static/`; design and modeling handoff files are in `design/`.
- JEV makes typed participation decisions in `bstom/jev.py`; the speech provider only generates dialogue. Keep decision and speech credentials and rate-limit gates separate. Do not restore repeated judgment calls to the speech model.
- Secrets belong only in local `.env.local`; never print, commit, embed in browser code, or include in export archives. `.env.example` contains placeholders.
- Preserve user records in `data/`. Use a temporary data directory and fake credentials for automated tests.
- Run `.venv/Scripts/python.exe -m pytest -q` for backend changes. Run `npm run check` for browser changes. Rebuild with `npm run build` when changing the character-lab bundle source.
- Confirm the actual server's `workspace_id`, title and port before reporting a local app as ready. `Bstom.cmd` launches this project and reuses its existing server.
- The Git remote and history are preserved. Do not push or publish private material as part of ordinary local development.
