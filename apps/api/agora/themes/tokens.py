"""The theme token contract and its validation.

A theme is data, never code: a fixed set of colours for a light and a dark
variant, plus a body font, a display font, a corner style and a density, each
chosen from a closed list. AGORA accepts no theme CSS, JavaScript, URLs or
font files, so a theme cannot track, phish or break anyone.

Every theme must keep text readable: the contrast rules below follow WCAG 2.2
(4.5:1 for body text, 3:1 for large text and interface marks) and are checked
on the server for both variants.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from agora.errors import DomainError

HEX = re.compile(r"^#[0-9a-fA-F]{6}$")

COLOR_TOKENS: dict[str, str] = {
    "ground": "Page background",
    "surface": "Panels, cards and inputs",
    "rail": "Navigation background",
    "rail_text": "Text on the navigation background",
    "text": "Main text",
    "text_muted": "Secondary text",
    "line": "Borders and dividers",
    "accent": "Primary buttons and the selected item",
    "accent_text": "Text on primary buttons",
    "money": "Amounts of money",
    "agent": "Agent labels and avatar rings",
    "danger": "Destructive actions and errors",
}

FONTS: dict[str, str] = {
    "system": "System UI",
    "public-sans": "Public Sans",
    "bricolage": "Bricolage Grotesque",
    "serif": "System serif",
    "mono": "System monospace",
}
RADII = ("sharp", "soft", "round")
DENSITIES = ("compact", "comfortable")


@dataclass(frozen=True)
class ContrastRule:
    foreground: str
    background: str
    minimum: float


CONTRAST_RULES: tuple[ContrastRule, ...] = (
    ContrastRule("text", "ground", 4.5),
    ContrastRule("text", "surface", 4.5),
    ContrastRule("text_muted", "ground", 4.5),
    ContrastRule("text_muted", "surface", 4.5),
    ContrastRule("rail_text", "rail", 4.5),
    ContrastRule("accent_text", "accent", 4.5),
    ContrastRule("money", "ground", 3.0),
    ContrastRule("money", "surface", 3.0),
    ContrastRule("agent", "ground", 3.0),
    ContrastRule("danger", "ground", 3.0),
)


def _channel(value: int) -> float:
    c = value / 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def luminance(hex_color: str) -> float:
    r, g, b = (int(hex_color[i : i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * _channel(r) + 0.7152 * _channel(g) + 0.0722 * _channel(b)


def contrast(a: str, b: str) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


class InvalidTheme(DomainError):
    code = "invalid_theme"

    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems


def validate(tokens: Mapping[str, Any]) -> dict[str, Any]:
    """Return a normalized copy of ``tokens`` or raise ``InvalidTheme`` listing every problem."""
    problems: list[str] = []
    allowed = {"light", "dark", "font_body", "font_display", "radius", "density"}
    for key in tokens:
        if key not in allowed:
            problems.append(f"unknown setting {key!r}")
    result: dict[str, Any] = {}
    for variant in ("light", "dark"):
        colors = tokens.get(variant)
        if not isinstance(colors, Mapping):
            problems.append(f"{variant}: missing colours")
            continue
        clean: dict[str, str] = {}
        for name in colors:
            if name not in COLOR_TOKENS:
                problems.append(f"{variant}: unknown colour {name!r}")
        for name in COLOR_TOKENS:
            value = colors.get(name)
            if not isinstance(value, str) or not HEX.match(value):
                problems.append(f"{variant}.{name}: use a colour like #1a2b3c")
            else:
                clean[name] = value.lower()
        if len(clean) == len(COLOR_TOKENS):
            for rule in CONTRAST_RULES:
                ratio = contrast(clean[rule.foreground], clean[rule.background])
                if ratio < rule.minimum:
                    problems.append(
                        f"{variant}: {rule.foreground} on {rule.background} has contrast "
                        f"{ratio:.2f}:1, needs {rule.minimum}:1"
                    )
        result[variant] = clean
    for key, options in (
        ("font_body", tuple(FONTS)),
        ("font_display", tuple(FONTS)),
        ("radius", RADII),
        ("density", DENSITIES),
    ):
        value = tokens.get(key)
        if value not in options:
            problems.append(f"{key}: choose one of {', '.join(options)}")
        else:
            result[key] = value
    if problems:
        raise InvalidTheme(problems)
    return result


def schema() -> dict[str, Any]:
    """Machine-readable contract, served to theme editors."""
    return {
        "colors": COLOR_TOKENS,
        "fonts": FONTS,
        "radii": list(RADII),
        "densities": list(DENSITIES),
        "contrast": [
            {"foreground": r.foreground, "background": r.background, "minimum": r.minimum}
            for r in CONTRAST_RULES
        ],
    }
