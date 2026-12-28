# WNT agent instructions

- WNT is a public QGIS plugin licensed under GPL-2.0-or-later. Use `HIDRONEXO <opensource@hidronexo.com>` for author, commit, and public metadata.
- Maintain QGIS 3.44+ compatibility on `qgis3` and QGIS 4 compatibility on `master`. Keep shared fixes aligned across both branches where their QGIS APIs allow it.
- WNT may import QGIS and Qt in its Processing algorithms and widgets. Keep reusable processing logic in `wnt/utils/` independent of dialogs where practical.
- Follow the Zen of Python: prefer simple, explicit, readable code. Avoid unnecessary abstractions, dependencies, configuration files, and parallel workflows. Preserve clear errors and existing behavior when simplifying.
- The installed plugin runs with the Python bundled with QGIS. Use that Python to install `packaging/requirements.txt` and run `python packaging/package_wnt.py`; this validates translations, runs pytest, and builds `wnt/wnt.zip`. Run tests marked `qgis` in the corresponding QGIS environment.
- The ZIP is uploaded manually to QGIS Plugins. Do not add a deployment workflow or include development tools in the plugin archive.
- Keep the ZIP file list in `packaging/plugin_files.cfg`; package the root `LICENSE` as `wnt/LICENSE`.
- Update the version and changelog in `wnt/metadata.txt` when preparing a release.
- Keep the plugin usable without private HIDRONEXO dependencies. WNT configures an external EPANET toolkit library at runtime and does not depend on `entoolkit`.
