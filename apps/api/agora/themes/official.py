"""Themes maintained by the AGORA project. Free, official, synced at startup."""

from __future__ import annotations

from typing import Any

AZULEJO: dict[str, Any] = {
    "light": {
        "ground": "#ffffff",
        "surface": "#f2f5fb",
        "rail": "#1338be",
        "rail_text": "#ffffff",
        "text": "#0e1a33",
        "text_muted": "#4a5878",
        "line": "#d8dfec",
        "accent": "#1338be",
        "accent_text": "#ffffff",
        "money": "#9a5600",
        "agent": "#0b7566",
        "danger": "#c2261b",
    },
    "dark": {
        "ground": "#0b1430",
        "surface": "#121d42",
        "rail": "#0a1a5c",
        "rail_text": "#e8eeff",
        "text": "#eef2ff",
        "text_muted": "#a9b5d6",
        "line": "#24315e",
        "accent": "#6e8bff",
        "accent_text": "#0b1430",
        "money": "#f5b83d",
        "agent": "#3ed1bb",
        "danger": "#ff7a6b",
    },
    "font_body": "public-sans",
    "font_display": "bricolage",
    "radius": "soft",
    "density": "comfortable",
}

FEIRA: dict[str, Any] = {
    "light": {
        "ground": "#ffffff",
        "surface": "#fff6cc",
        "rail": "#ffd60a",
        "rail_text": "#161616",
        "text": "#161616",
        "text_muted": "#4d4d4d",
        "line": "#e9dfa8",
        "accent": "#161616",
        "accent_text": "#ffd60a",
        "money": "#0b7a3e",
        "agent": "#6d28d9",
        "danger": "#c81e1e",
    },
    "dark": {
        "ground": "#141311",
        "surface": "#1f1d18",
        "rail": "#ffd60a",
        "rail_text": "#141311",
        "text": "#faf7ec",
        "text_muted": "#bdb7a3",
        "line": "#3a362a",
        "accent": "#ffd60a",
        "accent_text": "#141311",
        "money": "#4ade80",
        "agent": "#c4a5ff",
        "danger": "#ff7b7b",
    },
    "font_body": "system",
    "font_display": "bricolage",
    "radius": "sharp",
    "density": "comfortable",
}

CEDULA: dict[str, Any] = {
    "light": {
        "ground": "#f5f7f2",
        "surface": "#ffffff",
        "rail": "#0f3d2e",
        "rail_text": "#e9f3ec",
        "text": "#13221b",
        "text_muted": "#4b5e55",
        "line": "#d5ddd6",
        "accent": "#0f3d2e",
        "accent_text": "#ffffff",
        "money": "#6b3fa0",
        "agent": "#0e6e8c",
        "danger": "#b42318",
    },
    "dark": {
        "ground": "#0d1713",
        "surface": "#14211b",
        "rail": "#0a2a20",
        "rail_text": "#ddeee4",
        "text": "#e8f1ec",
        "text_muted": "#9fb3a9",
        "line": "#24362d",
        "accent": "#7fd1a8",
        "accent_text": "#0d1713",
        "money": "#c9a7f0",
        "agent": "#6cc7e3",
        "danger": "#ff8a7a",
    },
    "font_body": "public-sans",
    "font_display": "serif",
    "radius": "round",
    "density": "compact",
}

OFFICIAL_THEMES: tuple[dict[str, Any], ...] = (
    {
        "slug": "azulejo",
        "name": "Azulejo",
        "summary": "Cobalt and white, after the geometric tile murals of Brazilian civic "
        "buildings. The default theme.",
        "tokens": AZULEJO,
    },
    {
        "slug": "feira",
        "name": "Feira",
        "summary": "Sunflower yellow and black, like the hand-painted price boards of a "
        "street market. Money in leaf green.",
        "tokens": FEIRA,
    },
    {
        "slug": "cedula",
        "name": "Cédula",
        "summary": "Banknote greens with violet amounts and a serif voice. Compact.",
        "tokens": CEDULA,
    },
)

DEFAULT_THEME_SLUG = "azulejo"
