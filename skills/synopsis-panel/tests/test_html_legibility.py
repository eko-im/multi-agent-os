"""Legibility contract of the synopsis-panel HTML render.

The HTML golden compares bytes, so it kept passing while the most urgent rows were
the hardest to read: the light theme redefined the background but not the severity
colours. These tests measure the rendered CSS instead:

  1. every text colour reaches WCAG 2.x AA (4.5:1) on its background, in both themes;
  2. a HITL row names its severity in a word, never by emoji and colour alone.
"""

import re

import pytest

AA_NORMAL_TEXT = 4.5
VAR = re.compile(r"var\((--[\w-]+)\)")
SEVERITIES = {"URGENTE": "\U0001F534", "ALTA": "\U0001F7E0", "NORMAL": "\U0001F7E1"}


def _hitl(sev):
    return {"id": f"H-{sev}", "sev": sev, "glyph": SEVERITIES[sev], "tipo": "negocio",
            "risk": "R1", "decidir": "Escolher", "pediu": "agente", "prazo": "-"}


@pytest.fixture(scope="module")
def page(synopsis_fuse):
    rows = [_hitl(s) for s in SEVERITIES]
    fused = {
        "meta": {"compass_count": 2, "compass_candidates": 1, "hitl_count": 6,
                 "hitl_attached": 3, "hitl_orphan": 3, "scope": "all",
                 "generated_utc": "2026-01-01T00:00:00"},
        "domains": {"demo": [{"id": "P-1", "title": "with gates", "hitl": rows},
                             {"id": "P-2", "title": "flagged", "flags": ["stale"]}]},
        "hitl_unattached": rows,
    }
    return synopsis_fuse.render_html(fused, "demo")


def _declarations(body):
    pairs = (d.split(":", 1) for d in body.split(";") if ":" in d)
    return {k.strip(): v.strip() for k, v in pairs}


def _themes(css):
    """Return ({theme: variables}, css without the :root blocks)."""
    light = re.search(r"@media\(prefers-color-scheme:light\)\{:root\{([^}]*)\}\}", css)
    assert light, "light theme block not found"
    rest = css.replace(light.group(0), "")
    dark = re.search(r":root\{([^}]*)\}", rest)
    assert dark, "default :root block not found"
    base = _declarations(dark.group(1))
    return ({"dark": base, "light": {**base, **_declarations(light.group(1))}},
            rest.replace(dark.group(0), ""))


def _luminance(colour):
    digits = colour.lstrip("#")
    if len(digits) == 3:
        digits = "".join(c * 2 for c in digits)
    assert re.fullmatch(r"[0-9a-fA-F]{6}", digits), f"unsupported colour {colour!r}"
    channels = [int(digits[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    r, g, b = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(a, b):
    hi, lo = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def test_contrast_formula_matches_known_values():
    assert _contrast("#000", "#fff") == pytest.approx(21.0)
    assert _contrast("#777777", "#ffffff") == pytest.approx(4.48, abs=0.01)


@pytest.mark.parametrize("theme", ["dark", "light"])
def test_every_text_colour_reaches_aa(page, theme):
    css = re.search(r"<style>(.*?)</style>", page, re.S).group(1)
    themes, rules = _themes(css)
    variables = themes[theme]

    def resolve(value):
        return VAR.sub(lambda m: variables[m.group(1)], value)

    measured, failures = set(), []
    for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", rules):
        declared = _declarations(body)
        selector = selector.strip()
        surface = declared.get("background-color", declared.get("background"))
        if "color" not in declared:
            # A new surface without its own text colour would be measured against
            # --bg by every rule nested in it, and pass on unreadable text.
            assert surface is None, f"{selector} sets a background without a text colour"
            continue
        foreground = resolve(declared["color"])
        background = resolve(surface or "var(--bg)")
        ratio = _contrast(foreground, background)
        measured.add(selector)
        if ratio < AA_NORMAL_TEXT:
            failures.append(f"{selector}: {foreground} on {background} = {ratio:.2f}")

    # Guard against a parser that silently measures nothing.
    assert {"body", ".id", ".b.hitl", ".b.flag", ".hl", ".hl.urgente", ".hl.alta",
            "code"} <= measured
    assert not failures, f"{theme} theme below {AA_NORMAL_TEXT}:1 -> " + "; ".join(failures)


@pytest.mark.parametrize("sev", list(SEVERITIES))
def test_row_names_its_severity_in_a_word(page, sev):
    rows = re.findall(rf'<li class="hl {sev.lower()}">(.*?)</li>', page)
    assert len(rows) == 2, "expected one attached and one standalone row"
    for row in rows:
        assert row.startswith(f"{SEVERITIES[sev]} {sev} ")
