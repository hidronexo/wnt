"""Processing widget helpers used by Water Network Tools algorithms."""

from pathlib import Path

from qgis.PyQt.QtWidgets import QComboBox
try:
    from processing.gui.wrappers import WidgetWrapper
except ImportError:
    class WidgetWrapper:  # type: ignore[no-redef]  # pragma: no cover - used only when Processing GUI is unavailable
        pass

from ..utils.utils_tin import surface_names


class LandXmlSurfaceWidgetWrapper(WidgetWrapper):
    """Editable combo box populated from the selected LandXML file."""

    def createWidget(self, **kwargs):
        self._file_wrapper = None
        widget = QComboBox()
        widget.setEditable(True)
        widget.currentTextChanged.connect(
            lambda _text: self.widgetValueHasChanged.emit(self)
        )
        return widget

    def postInitialize(self, wrappers):
        file_parameter = self.parameterDefinition().metadata().get("landxml_file_parameter")
        for wrapper in wrappers:
            try:
                parameter_name = wrapper.parameterDefinition().name()
            except AttributeError:
                continue
            if parameter_name == file_parameter:
                self._file_wrapper = wrapper
                wrapper.widgetValueHasChanged.connect(lambda _wrapper: self._refresh_surfaces())
                file_widget = getattr(wrapper, "widget", None)
                line_edit = getattr(file_widget, "leText", None)
                if line_edit is not None:
                    line_edit.textChanged.connect(lambda _text: self._refresh_surfaces())
                combo = getattr(wrapper, "combo", None)
                if combo is not None:
                    combo.currentTextChanged.connect(lambda _text: self._refresh_surfaces())
                break
        self._refresh_surfaces()

    def setWidgetValue(self, value, context):
        self._set_combo_text(str(value or ""))

    def widgetValue(self):
        return self.widget.currentText().strip()

    def _selected_file(self):
        if self._file_wrapper is None:
            return ""
        for accessor_name in ("value", "widgetValue", "parameterValue"):
            accessor = getattr(self._file_wrapper, accessor_name, None)
            if accessor is None:
                continue
            value = accessor()
            if isinstance(value, (list, tuple)):
                value = value[0] if value else ""
            if value:
                return str(value)
        return ""

    def _refresh_surfaces(self):
        current = self.value()
        names = []
        landxml_file = self._selected_file()
        if landxml_file and not Path(landxml_file).is_file() and ";" in landxml_file:
            landxml_file = landxml_file.split(";", 1)[0]
        error_message = ""
        if landxml_file and Path(landxml_file).is_file():
            try:
                names = surface_names(landxml_file)
            except Exception as exc:
                error_message = self.tr("Could not read LandXML surfaces: {}").format(exc)
                names = []
        elif landxml_file:
            error_message = self.tr("LandXML file was not found: {}").format(landxml_file)

        self.widget.blockSignals(True)
        self.widget.clear()
        self.widget.addItems(names)
        self.widget.setToolTip(error_message)
        if current:
            self._set_combo_text(current)
        elif names:
            self.widget.setCurrentText(names[0])
        self.widget.blockSignals(False)

    def value(self):
        return self.widget.currentText().strip()

    def setValue(self, value):
        self._set_combo_text(str(value or ""))

    def _set_combo_text(self, value):
        index = self.widget.findText(value)
        if index >= 0:
            self.widget.setCurrentIndex(index)
        else:
            self.widget.setEditText(value)
