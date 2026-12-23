from __future__ import annotations

from PySide6.QtCore import Property, QObject, Signal, Slot

from vroom.theme import MaterialPalette, generate_material_palette


class ThemeBridge(QObject):
    """Reactive Material You (M3) theme tokens exposed to QML."""

    paletteChanged = Signal()

    def __init__(self, seed_color: str = "#6750A4", dark_mode: bool = True, parent=None) -> None:
        super().__init__(parent)
        self._palette: MaterialPalette = generate_material_palette(seed_color, dark_mode)

    @Slot(str, bool)
    def apply(self, seed_color: str, dark_mode: bool) -> None:
        self._palette = generate_material_palette(seed_color, dark_mode)
        self.paletteChanged.emit()

    @Property(bool, notify=paletteChanged)
    def darkMode(self) -> bool:
        return self._palette.dark_mode

    @Property(str, notify=paletteChanged)
    def seedColor(self) -> str:
        return self._palette.seed_color

    @Property(str, notify=paletteChanged)
    def primary(self) -> str:
        return self._palette.primary

    @Property(str, notify=paletteChanged)
    def onPrimary(self) -> str:
        return self._palette.on_primary

    @Property(str, notify=paletteChanged)
    def primaryContainer(self) -> str:
        return self._palette.primary_container

    @Property(str, notify=paletteChanged)
    def onPrimaryContainer(self) -> str:
        return self._palette.on_primary_container

    @Property(str, notify=paletteChanged)
    def secondary(self) -> str:
        return self._palette.secondary

    @Property(str, notify=paletteChanged)
    def onSecondary(self) -> str:
        return self._palette.on_secondary

    @Property(str, notify=paletteChanged)
    def secondaryContainer(self) -> str:
        return self._palette.secondary_container

    @Property(str, notify=paletteChanged)
    def onSecondaryContainer(self) -> str:
        return self._palette.on_secondary_container

    @Property(str, notify=paletteChanged)
    def tertiary(self) -> str:
        return self._palette.tertiary

    @Property(str, notify=paletteChanged)
    def onTertiary(self) -> str:
        return self._palette.on_tertiary

    @Property(str, notify=paletteChanged)
    def tertiaryContainer(self) -> str:
        return self._palette.tertiary_container

    @Property(str, notify=paletteChanged)
    def onTertiaryContainer(self) -> str:
        return self._palette.on_tertiary_container

    @Property(str, notify=paletteChanged)
    def error(self) -> str:
        return self._palette.error

    @Property(str, notify=paletteChanged)
    def onError(self) -> str:
        return self._palette.on_error

    @Property(str, notify=paletteChanged)
    def errorContainer(self) -> str:
        return self._palette.error_container

    @Property(str, notify=paletteChanged)
    def onErrorContainer(self) -> str:
        return self._palette.on_error_container

    @Property(str, notify=paletteChanged)
    def surface(self) -> str:
        return self._palette.surface

    @Property(str, notify=paletteChanged)
    def surfaceDim(self) -> str:
        return self._palette.surface_dim

    @Property(str, notify=paletteChanged)
    def surfaceBright(self) -> str:
        return self._palette.surface_bright

    @Property(str, notify=paletteChanged)
    def surfaceContainerLowest(self) -> str:
        return self._palette.surface_container_lowest

    @Property(str, notify=paletteChanged)
    def surfaceContainerLow(self) -> str:
        return self._palette.surface_container_low

    @Property(str, notify=paletteChanged)
    def surfaceContainer(self) -> str:
        return self._palette.surface_container

    @Property(str, notify=paletteChanged)
    def surfaceContainerHigh(self) -> str:
        return self._palette.surface_container_high

    @Property(str, notify=paletteChanged)
    def surfaceContainerHighest(self) -> str:
        return self._palette.surface_container_highest

    @Property(str, notify=paletteChanged)
    def onSurface(self) -> str:
        return self._palette.on_surface

    @Property(str, notify=paletteChanged)
    def onSurfaceVariant(self) -> str:
        return self._palette.on_surface_variant

    @Property(str, notify=paletteChanged)
    def outline(self) -> str:
        return self._palette.outline

    @Property(str, notify=paletteChanged)
    def outlineVariant(self) -> str:
        return self._palette.outline_variant

    @Property(str, notify=paletteChanged)
    def inverseSurface(self) -> str:
        return self._palette.inverse_surface

    @Property(str, notify=paletteChanged)
    def inverseOnSurface(self) -> str:
        return self._palette.inverse_on_surface

    @Property(str, notify=paletteChanged)
    def inversePrimary(self) -> str:
        return self._palette.inverse_primary

    @Property(str, notify=paletteChanged)
    def scrim(self) -> str:
        return self._palette.scrim
