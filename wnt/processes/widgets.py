"""Processing widget helpers used by Water Network Tools algorithms."""

from pathlib import Path

from qgis.PyQt.QtWidgets import QComboBox
from qgis.PyQt.QtCore import QTimer
from qgis.core import (
    QgsProcessingContext, QgsProcessingFeatureSourceDefinition, QgsProcessingUtils,
    QgsProject, QgsVectorLayer, QgsWkbTypes,
)
try:
    from processing.gui.wrappers import EnumWidgetWrapper, WidgetWrapper, FeatureSourceWidgetWrapper
except ImportError:
    class WidgetWrapper:  # type: ignore[no-redef]  # pragma: no cover - used only when Processing GUI is unavailable
        pass

    class EnumWidgetWrapper(WidgetWrapper):  # type: ignore[no-redef]  # pragma: no cover
        pass

    class FeatureSourceWidgetWrapper(WidgetWrapper):  # type: ignore[no-redef]  # pragma: no cover
        pass

from ..utils.parameter_rules import enabled


def wrapper_value(wrapper):
    for accessor in ('widgetValue', 'parameterValue', 'value'):
        method = getattr(wrapper, accessor, None)
        if callable(method):
            try:
                return method()
            except (AttributeError, TypeError):
                continue
    return None


class DependencyMixin:
    """Coordinate dependent controls while preserving their native wrappers."""

    def postInitialize(self, wrappers):
        super().postInitialize(wrappers)
        self._rule_wrappers = list(wrappers)
        self._dependency_timer = QTimer()
        self._dependency_timer.setSingleShot(True)
        self._dependency_timer.setInterval(200)
        self._dependency_timer.timeout.connect(self._refresh_dependencies)
        for wrapper in wrappers:
            signal = getattr(wrapper, 'widgetValueHasChanged', None)
            if signal is not None:
                signal.connect(self._refresh_dependencies)
            widget = getattr(wrapper, 'widget', None)
            line_edit = getattr(widget, 'leText', None)
            if line_edit is not None:
                line_edit.textChanged.connect(lambda *_args: self._dependency_timer.start())
            for signal_name in ('currentIndexChanged', 'layerChanged', 'textChanged'):
                signal = getattr(widget, signal_name, None)
                if signal is not None:
                    signal.connect(self._refresh_dependencies)
        self._refresh_dependencies()

    def _refresh_dependencies(self, *_args):
        values = {wrapper.parameterDefinition().name(): wrapper_value(wrapper)
                  for wrapper in self._rule_wrappers}
        for wrapper in self._rule_wrappers:
            metadata = wrapper.parameterDefinition().metadata()
            rules = metadata.get('wnt_enabled_when', [])
            visible_rules = metadata.get('wnt_visible_when', [])
            if not rules and not visible_rules:
                continue
            widget = getattr(wrapper, 'widget', None)
            if widget is None and hasattr(wrapper, 'wrappedWidget'):
                widget = wrapper.wrappedWidget()
            if widget is not None:
                if rules:
                    widget.setEnabled(enabled(rules, values))
                if visible_rules:
                    widget.setVisible(enabled(visible_rules, values))


class ConditionalEnumWidgetWrapper(DependencyMixin, EnumWidgetWrapper):
    """Native enum control with shared parameter dependencies."""


class ConditionalSourceWidgetWrapper(DependencyMixin, FeatureSourceWidgetWrapper):
    """Native source control with shared parameter dependencies."""


class ElevationSourceWidgetWrapper(EnumWidgetWrapper):
    """Keep the original enum values while hiding endpoint Z for 2D layers."""

    def postInitialize(self, wrappers):
        metadata = self.parameterDefinition().metadata()
        self._z_index = metadata['line_z_option']
        self._source = next(
            wrapper for wrapper in wrappers
            if wrapper.parameterDefinition().name() == metadata['line_source_parameter']
        )
        self._dependent = [
            (wrapper, wrapper.parameterDefinition().metadata()['elevation_mode'])
            for wrapper in wrappers if 'elevation_mode' in wrapper.parameterDefinition().metadata()
        ]
        self._source.widgetValueHasChanged.connect(self._refresh_controls)
        self.widget.currentIndexChanged.connect(self._refresh_controls)
        self._refresh_controls()

    def _refresh_controls(self, *_args):
        layer = wrapper_value(self._source)
        if isinstance(layer, QgsProcessingFeatureSourceDefinition):
            layer = layer.source.staticValue()
        if isinstance(layer, str) and layer:
            context = QgsProcessingContext()
            context.setProject(QgsProject.instance())
            layer = QgsProcessingUtils.mapLayerFromString(layer, context, allowLoadingNewLayers=False)
        has_z = isinstance(layer, QgsVectorLayer) and QgsWkbTypes.hasZ(layer.wkbType())
        self.widget.view().setRowHidden(self._z_index, not has_z)
        self.widget.model().item(self._z_index).setEnabled(has_z)
        if not has_z and self.widget.currentIndex() == self._z_index:
            self.widget.setCurrentIndex(0)
        for wrapper, mode in self._dependent:
            widget = getattr(wrapper, 'widget', None)
            if widget is None:
                widget = wrapper.wrappedWidget()
            if widget is not None:
                widget.setEnabled(self.widget.currentIndex() == mode)


class LandXmlSurfaceWidgetWrapper(WidgetWrapper):
    """Editable combo box populated from the selected LandXML file."""

    def createWidget(self, **kwargs):
        self._file_wrapper = None
        self._refresh_timer = QTimer()
        self._refresh_timer.setSingleShot(True)
        self._refresh_timer.setInterval(200)
        self._refresh_timer.timeout.connect(self._refresh_surfaces)
        widget = QComboBox()
        widget.setEditable(not self.parameterDefinition().metadata().get('surface_choice_only', False))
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
                line_edit = getattr(getattr(wrapper, 'widget', None), 'leText', None)
                if line_edit is not None:
                    line_edit.textChanged.connect(lambda *_args: self._refresh_timer.start())
                combo = getattr(wrapper, 'combo', None)
                if combo is not None:
                    combo.currentTextChanged.connect(lambda *_args: self._refresh_timer.start())
                break
        self._refresh_surfaces()

    def setWidgetValue(self, value, context):
        self._set_combo_text(str(value or ""))

    def widgetValue(self):
        return self.widget.currentText().strip()

    def _selected_file(self):
        if self._file_wrapper is None:
            return ""
        value = wrapper_value(self._file_wrapper)
        if isinstance(value, (list, tuple)):
            value = value[0] if value else ''
        return str(value or '')

    def _refresh_surfaces(self):
        current = self.value()
        names = []
        landxml_file = self._selected_file()
        if landxml_file and not Path(landxml_file).is_file() and ';' in landxml_file:
            landxml_file = landxml_file.split(';', 1)[0]
        if landxml_file and Path(landxml_file).is_file():
            try:
                from ..utils.utils_tin import surface_names

                names = surface_names(landxml_file)
            except Exception:
                names = []

        self.widget.blockSignals(True)
        self.widget.clear()
        self.widget.addItems(names)
        if current in names:
            self._set_combo_text(current)
        elif names:
            self.widget.setCurrentText(names[0])
        self.widget.blockSignals(False)
        if current != self.value():
            self.widgetValueHasChanged.emit(self)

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


def _network_names(path, *, sewer=False):
    """Read network choices only when a file has been selected."""
    from ..utils.safe_xml import parse

    root = parse(path).getroot()
    if sewer:
        from ..utils.utils_landxml import sewer_network_names

        return sewer_network_names(root)
    if root.tag == 'wntNetworkStore':
        return [network.get('id') for network in root.findall('network')]
    return []


class XmlChoiceWidgetWrapper(LandXmlSurfaceWidgetWrapper):
    """List the networks in the selected file. A blank choice imports all."""

    def _refresh_surfaces(self):
        current = self.value()
        names = []
        reason = ''
        sewer = self.parameterDefinition().metadata().get("sewer_networks", False)
        try:
            path = self._selected_file()
            if path and Path(path).is_file():
                names = _network_names(path, sewer=sewer)
        except (OSError, ValueError, SyntaxError) as exc:
            reason = str(exc)
        self.widget.blockSignals(True)
        self.widget.clear()
        self.widget.addItems([''] + [name for name in dict.fromkeys(names) if name])
        if current in names:
            self.widget.setCurrentText(current)
        self.widget.setEnabled(any(names))
        self.widget.setToolTip(reason)
        self.widget.blockSignals(False)
        if current != self.value():
            self.widgetValueHasChanged.emit(self)

def configure_native_panel(panel):
    """Connect WNT controls to the native QGIS 4 Processing panel."""
    context = panel.processingContext()
    if context is not None and context.project() is None:
        context.setProject(QgsProject.instance())
    wrappers = {wrapper.parameterDefinition().name(): wrapper for wrapper in panel.wrappers()}
    metadata = {name: wrapper.parameterDefinition().metadata() for name, wrapper in wrappers.items()}
    choices = {}
    for name, settings in metadata.items():
        file_name = settings.get('landxml_file_parameter')
        if file_name:
            choices[name] = connect_file_choices(
                wrappers[name], wrappers[file_name], network_names=name == 'NETWORK_NAMES'
            )

    controllers = {controller for settings in metadata.values()
                   for key in ('wnt_enabled_when', 'wnt_visible_when')
                   for controller, _ in settings.get(key, [])}
    controllers.update(settings['line_source_parameter'] for settings in metadata.values()
                       if 'line_source_parameter' in settings)

    def refresh(*_args):
        values = {name: wrappers[name].parameterValue() for name in controllers if name in wrappers}
        for name, settings in metadata.items():
            source_name = settings.get('line_source_parameter')
            if source_name:
                layer = values[source_name]
                if isinstance(layer, QgsProcessingFeatureSourceDefinition):
                    layer = layer.source.staticValue()
                if isinstance(layer, str) and layer:
                    layer = QgsProject.instance().mapLayer(layer) or QgsProcessingUtils.mapLayerFromString(
                        layer, panel.processingContext() or QgsProcessingContext(), allowLoadingNewLayers=False,
                    )
                combo = wrappers[name].wrappedWidget()
                index = settings['line_z_option']
                has_z = isinstance(layer, QgsVectorLayer) and QgsWkbTypes.hasZ(layer.wkbType())
                combo.view().setRowHidden(index, not has_z)
                combo.model().item(index).setEnabled(has_z)
                if not has_z and combo.currentIndex() == index:
                    combo.setCurrentIndex(0)
                    values[name] = 0

        for name, settings in metadata.items():
            visible_rules = settings.get('wnt_visible_when')
            if visible_rules:
                wrappers[name].wrappedWidget().setVisible(enabled(visible_rules, values))
            rules = settings.get('wnt_enabled_when')
            elevation_mode = settings.get('elevation_mode')
            if rules:
                active = enabled(rules, values)
            elif elevation_mode is not None:
                active = values.get('ELEVATION_SOURCE') == elevation_mode
            elif settings.get('epanet_existing_only'):
                active = values.get('WORKFLOW') == 0
            elif settings.get('epanet_scratch_only'):
                active = values.get('WORKFLOW') == 1
            else:
                continue
            control = choices[name] if name in choices else wrappers[name].wrappedWidget()
            control.setEnabled(active)

    for wrapper in wrappers.values():
        wrapper.widgetValueHasChanged.connect(refresh)
    refresh()


def connect_file_choices(wrapper, file_wrapper, network_names):
    """Use a combo to edit the string the native wrapper supplies to Processing."""
    sewer = wrapper.parameterDefinition().metadata().get("sewer_networks", False)
    editor = wrapper.wrappedWidget()
    combo = QComboBox(editor.parentWidget())
    combo.setObjectName('wnt_file_choice_' + wrapper.parameterDefinition().name())
    combo.setEditable(not wrapper.parameterDefinition().metadata().get('surface_choice_only', False))
    editor.parentWidget().layout().replaceWidget(editor, combo)
    editor.hide()
    combo.currentTextChanged.connect(editor.setText)

    def sync_editor(text):
        if text != combo.currentText():
            combo.setEditText(text)

    editor.textChanged.connect(sync_editor)

    def refresh(*_args):
        path = str(file_wrapper.parameterValue() or '')
        names = []
        if path and Path(path).is_file():
            try:
                if network_names:
                    names = _network_names(path, sewer=sewer)
                    names = [''] + [name for name in dict.fromkeys(names) if name]
                else:
                    from ..utils.utils_tin import surface_names

                    names = surface_names(path)
            except (OSError, ValueError, SyntaxError):
                names = []
        current = editor.text()
        combo.blockSignals(True)
        combo.clear()
        combo.addItems(names)
        if current in names:
            combo.setCurrentText(current)
        combo.blockSignals(False)
        editor.setText(combo.currentText())

    timer = QTimer(combo)
    timer.setSingleShot(True)
    timer.setInterval(200)
    timer.timeout.connect(refresh)
    file_wrapper.widgetValueHasChanged.connect(lambda *_args: timer.start())
    refresh()
    return combo
