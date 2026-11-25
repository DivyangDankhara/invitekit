"""The editor's stylesheet uses the design tokens only (DESIGN.md: Typography, Layout, Shapes).

A text size, spacing, corner, line height or shadow written as a raw value instead of a token is
how sizes drift apart: this test names each one, with its line, so it is fixed where it is added.
"""

import re
from pathlib import Path

CSS = Path(__file__).resolve().parents[1] / "src" / "invitekit" / "ui" / "static" / "app.css"

SPACING = re.compile(r"^(padding|margin)(-(top|right|bottom|left))?$|^(row-|column-)?gap$")
RAW_PX = re.compile(r"(?<![\w-])-?\d+(\.\d+)?px")


def declarations():
    """(line number, property, value) for every declaration outside the :root token blocks
    (and the @font-face blocks, whose "font-weight: 400 800" describes a font file)."""
    text = CSS.read_text(encoding="utf-8")
    text = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
    out = []
    depth_root = None
    depth = 0
    line = 1
    i = 0
    token = ""
    while i < len(text):
        ch = text[i]
        if ch == "{":
            head = token.strip().split(";")[-1].strip()
            depth += 1
            if (head.endswith(":root") or head.startswith("@font-face")) and depth_root is None:
                depth_root = depth  # token blocks, and the font files' own descriptors
            token = ""
        elif ch == "}" or ch == ";":
            part = token.strip()
            if ":" in part and depth_root is None and not part.startswith("@"):
                prop, value = part.split(":", 1)
                out.append((line - part.count("\n") - (0 if ch == ";" else 0), prop.strip(), value.strip()))
            if ch == "}":
                if depth_root == depth:
                    depth_root = None
                depth -= 1
            token = ""
        else:
            token += ch
        if ch == "\n":
            line += 1
        i += 1
    return out


def problems():
    found = []
    for line, prop, value in declarations():
        v = value.replace("!important", "").strip()
        if prop.startswith("--"):
            found.append((line, prop, v, "set tokens in :root only"))
        elif prop == "font-size":
            if not re.fullmatch(r"var\(--t-[\w-]+\)|inherit|0", v):
                found.append((line, prop, v, "use a --t-* text size"))
        elif prop == "font":
            if v != "inherit" and not re.search(r"\bvar\(--t-[\w-]+\)/var\(--lh-\w+\)", v):
                found.append((line, prop, v, "use font: WEIGHT var(--t-*)/var(--lh-*) FAMILY"))
        elif prop == "line-height":
            if not re.fullmatch(r"var\(--lh-\w+\)|0|1", v):
                found.append((line, prop, v, "use a --lh-* line height"))
        elif prop == "font-weight":
            if v not in {"400", "500", "600", "700"}:
                found.append((line, prop, v, "use 400, 500, 600 or 700"))
        elif SPACING.match(prop):
            raw = [m.group(0) for m in RAW_PX.finditer(v) if m.group(0) not in ("0px", "1px")]
            if raw:
                found.append((line, prop, v, "use --sp-* spacing (1px only for hairlines)"))
        elif prop == "border-radius":
            if not re.fullmatch(r"((var\(--r-\w+\)|0|50%)\s*)+", v):
                found.append((line, prop, v, "use a --r-* corner (or 50% for a circle)"))
        elif re.search(r"#[0-9a-fA-F]{3,8}\b", v):
            found.append((line, prop, v, "name the colour in :root and use var(--…)"))
        elif prop == "box-shadow":
            if not re.fullmatch(r"(var\(--(shadow|ring)-[\w-]+\)|none|(inset )?0 0 0 \d+px var\(--[\w-]+\)|inset \d+px 0 0 var\(--[\w-]+\)|0 0 0 1px rgba\([^)]*\))(,\s*.*)?", v):
                found.append((line, prop, v, "use a --shadow-* (rings and the left rule of a notice are fine)"))
    return found


def test_the_stylesheet_uses_the_design_tokens():
    found = problems()
    report = "\n".join(f"app.css:{ln}  {prop}: {v}  ← {why}" for ln, prop, v, why in found)
    assert not found, f"{len(found)} values are not design tokens:\n{report}"


def test_every_token_used_is_defined():
    """A colour or size that is not in :root (an old name, a typing slip) would silently do nothing."""
    text = CSS.read_text(encoding="utf-8")
    defined = set(re.findall(r"(--[\w-]+)\s*:", text[text.index(":root {"):text.index("}", text.index(":root {"))]))
    local = {"--tilt", "--i", "--c"}  # set on one element from the page, e.g. how far a home card leans
    used = set(re.findall(r"var\((--[\w-]+)", text))
    assert not used - defined - local, f"not defined in :root: {sorted(used - defined - local)}"


def test_colours_are_named_by_role():
    """One meaning per colour: the tokens say what a colour is for, never which colour it is."""
    text = CSS.read_text(encoding="utf-8")
    hues = re.findall(r"--(?:marigold|kumkum|mat|green|blue|red|yellow|orange)[\w-]*\s*:", text)
    assert not hues, f"name these by role (action, done, amber, blocked…): {hues}"


def test_the_pages_keep_to_the_standard_controls():
    """One control per kind of choice (DESIGN.md, Components): no native dropdowns, and every page's
    main button sits in the bar at the bottom (js/frame.js), not in a footer of its own."""
    static = CSS.parent
    sources = {p.name: p.read_text(encoding="utf-8") for p in [*sorted((static / "js").glob("*.js")), static / "index.html"]}
    for name, text in sources.items():
        code = re.sub(r"/\*.*?\*/|//[^\n]*", "", text, flags=re.S)
        assert "<select" not in code and 'h("select"' not in code, f"{name}: use choiceButton() or pickerButton(), not a dropdown"
        assert "page__foot" not in code, f"{name}: put the page's buttons in actionBar() (js/frame.js)"
    for name in ("guests.js", "make.js", "send.js", "newpage.js"):
        assert "actionBar(" in sources[name], f"{name}: every page ends in the action bar"
    assert 'id="designBar"' in sources["index.html"]


def test_the_check_itself_sees_raw_values():
    # the parser must find the declarations, or the test above passes for nothing
    decls = declarations()
    assert len(decls) > 500
    assert any(prop == "font-size" for _, prop, _ in decls)


def test_hover_effects_only_where_there_is_hover():
    """DESIGN.md, Motion: a tap on a phone must not leave a hover effect stuck."""
    text = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), CSS.read_text(encoding="utf-8"), flags=re.S)
    outside, depth, hover_depth, line, token = [], 0, None, 1, ""
    for ch in text:
        if ch == "{":
            head = token.strip().split(";")[-1].strip().split("}")[-1].strip()
            depth += 1
            if head.startswith("@media") and "hover: hover" in head and hover_depth is None:
                hover_depth = depth
            elif ":hover" in head and hover_depth is None:
                outside.append((line, head))
            token = ""
        elif ch == "}":
            if hover_depth == depth:
                hover_depth = None
            depth -= 1
            token = ""
        else:
            token += ch
        if ch == "\n":
            line += 1
    assert not outside, f"put these inside @media (hover: hover): {outside}"
