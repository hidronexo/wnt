# WNT agent instructions

- WNT is a public QGIS plugin licensed under GPL-2.0-or-later. Use `HIDRONEXO <opensource@hidronexo.com>` for author, commit, and public metadata.
- Maintain QGIS 3 compatibility on `qgis3` and QGIS 4 compatibility on `master`. Keep shared fixes aligned across both branches where their QGIS APIs allow it.
- WNT may import QGIS and Qt in its Processing algorithms and widgets. Keep reusable processing logic in `wnt/utils/` independent of dialogs where practical.
- The installed plugin runs with the Python bundled with QGIS. Run `python -m pytest -q -m "not qgis"` for tests that do not require QGIS. Run tests marked `qgis` in the corresponding QGIS Python environment.
- Keep the version synchronized in `pyproject.toml` and `wnt/metadata.txt`. Update both files manually or run `cz bump` if Commitizen is installed. Update the changelog in `wnt/metadata.txt` by hand.
- Keep the plugin usable without private HIDRONEXO dependencies. WNT configures an external EPANET toolkit library at runtime and does not depend on `entoolkit`.
