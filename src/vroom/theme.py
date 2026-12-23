from __future__ import annotations

import colorsys
from dataclasses import dataclass


def _hex_to_rgb(hex_color: str) -> tuple[float, float, float]:
    h = hex_color.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6:
        h = "6750A4"
    try:
        r = int(h[0:2], 16) / 255.0
        g = int(h[2:4], 16) / 255.0
        b = int(h[4:6], 16) / 255.0
        return r, g, b
    except ValueError:
        return 0.404, 0.314, 0.643


def _rgb_to_hex(r: float, g: float, b: float) -> str:
    ri = max(0, min(255, round(r * 255)))
    gi = max(0, min(255, round(g * 255)))
    bi = max(0, min(255, round(b * 255)))
    return f"#{ri:02X}{gi:02X}{bi:02X}"


def _tone(hue: float, sat: float, tone_pct: float) -> str:
    """Material 3 tonal step approximation (0 = black, 100 = white)."""
    lightness = max(0.0, min(1.0, tone_pct / 100.0))
    # Reduce saturation slightly at extreme lightness for authentic M3 tonal feel
    chroma_scale = 1.0 - abs(lightness - 0.5) * 0.45
    eff_sat = max(0.0, min(1.0, sat * chroma_scale))
    r, g, b = colorsys.hls_to_rgb(hue % 1.0, lightness, eff_sat)
    return _rgb_to_hex(r, g, b)


@dataclass(frozen=True)
class MaterialPalette:
    dark_mode: bool
    seed_color: str

    primary: str
    on_primary: str
    primary_container: str
    on_primary_container: str

    secondary: str
    on_secondary: str
    secondary_container: str
    on_secondary_container: str

    tertiary: str
    on_tertiary: str
    tertiary_container: str
    on_tertiary_container: str

    error: str
    on_error: str
    error_container: str
    on_error_container: str

    surface: str
    surface_dim: str
    surface_bright: str
    surface_container_lowest: str
    surface_container_low: str
    surface_container: str
    surface_container_high: str
    surface_container_highest: str

    on_surface: str
    on_surface_variant: str
    outline: str
    outline_variant: str

    inverse_surface: str
    inverse_on_surface: str
    inverse_primary: str
    scrim: str


def generate_material_palette(seed_color: str = "#6750A4", dark_mode: bool = True) -> MaterialPalette:
    """Generate a Material 3 dynamic tonal palette from a seed color and light/dark mode."""
    r, g, b = _hex_to_rgb(seed_color)
    h, _l, s = colorsys.rgb_to_hls(r, g, b)

    # Clamp chroma per key role following M3 tonal palette proportions
    p_sat = max(0.32, min(0.72, s if s > 0.08 else 0.48))
    s_sat = max(0.12, min(0.28, p_sat * 0.36))
    t_hue = (h + 0.1667) % 1.0  # +60 deg analogous accent
    t_sat = max(0.24, min(0.55, p_sat * 0.72))
    n_sat = max(0.04, min(0.11, p_sat * 0.14))
    nv_sat = max(0.08, min(0.18, p_sat * 0.24))
    e_hue = 0.01  # M3 error red
    e_sat = 0.72

    if dark_mode:
        return MaterialPalette(
            dark_mode=True,
            seed_color=seed_color,
            primary=_tone(h, p_sat, 80),
            on_primary=_tone(h, p_sat, 20),
            primary_container=_tone(h, p_sat, 30),
            on_primary_container=_tone(h, p_sat, 90),
            secondary=_tone(h, s_sat, 80),
            on_secondary=_tone(h, s_sat, 20),
            secondary_container=_tone(h, s_sat, 30),
            on_secondary_container=_tone(h, s_sat, 90),
            tertiary=_tone(t_hue, t_sat, 80),
            on_tertiary=_tone(t_hue, t_sat, 20),
            tertiary_container=_tone(t_hue, t_sat, 30),
            on_tertiary_container=_tone(t_hue, t_sat, 90),
            error=_tone(e_hue, e_sat, 80),
            on_error=_tone(e_hue, e_sat, 20),
            error_container=_tone(e_hue, e_sat, 30),
            on_error_container=_tone(e_hue, e_sat, 90),
            surface=_tone(h, n_sat, 7),
            surface_dim=_tone(h, n_sat, 6),
            surface_bright=_tone(h, n_sat, 24),
            surface_container_lowest=_tone(h, n_sat, 4),
            surface_container_low=_tone(h, n_sat, 10),
            surface_container=_tone(h, n_sat, 13),
            surface_container_high=_tone(h, n_sat, 17),
            surface_container_highest=_tone(h, n_sat, 22),
            on_surface=_tone(h, n_sat, 90),
            on_surface_variant=_tone(h, nv_sat, 76),
            outline=_tone(h, nv_sat, 56),
            outline_variant=_tone(h, nv_sat, 28),
            inverse_surface=_tone(h, n_sat, 90),
            inverse_on_surface=_tone(h, n_sat, 18),
            inverse_primary=_tone(h, p_sat, 40),
            scrim="#000000",
        )

    return MaterialPalette(
        dark_mode=False,
        seed_color=seed_color,
        primary=_tone(h, p_sat, 40),
        on_primary=_tone(h, p_sat, 100),
        primary_container=_tone(h, p_sat, 90),
        on_primary_container=_tone(h, p_sat, 12),
        secondary=_tone(h, s_sat, 40),
        on_secondary=_tone(h, s_sat, 100),
        secondary_container=_tone(h, s_sat, 90),
        on_secondary_container=_tone(h, s_sat, 12),
        tertiary=_tone(t_hue, t_sat, 40),
        on_tertiary=_tone(t_hue, t_sat, 100),
        tertiary_container=_tone(t_hue, t_sat, 90),
        on_tertiary_container=_tone(t_hue, t_sat, 12),
        error=_tone(e_hue, e_sat, 40),
        on_error=_tone(e_hue, e_sat, 100),
        error_container=_tone(e_hue, e_sat, 90),
        on_error_container=_tone(e_hue, e_sat, 12),
        surface=_tone(h, n_sat, 98),
        surface_dim=_tone(h, n_sat, 88),
        surface_bright=_tone(h, n_sat, 99),
        surface_container_lowest=_tone(h, n_sat, 100),
        surface_container_low=_tone(h, n_sat, 96),
        surface_container=_tone(h, n_sat, 93),
        surface_container_high=_tone(h, n_sat, 90),
        surface_container_highest=_tone(h, n_sat, 86),
        on_surface=_tone(h, n_sat, 12),
        on_surface_variant=_tone(h, nv_sat, 34),
        outline=_tone(h, nv_sat, 48),
        outline_variant=_tone(h, nv_sat, 80),
        inverse_surface=_tone(h, n_sat, 20),
        inverse_on_surface=_tone(h, n_sat, 95),
        inverse_primary=_tone(h, p_sat, 80),
        scrim="#000000",
    )
