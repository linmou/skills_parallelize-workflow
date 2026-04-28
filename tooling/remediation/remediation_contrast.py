#!/usr/bin/env python3
# Purpose: remediate Office text contrast using the hue-preserving Office contrast implementation for the Ally Contrast rule.

from __future__ import annotations

import colorsys
import json
import re
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any, Final
from xml.etree import ElementTree as ET

from tooling.remediation.office_package_validation import rewrite_zip_member_bytes
from tooling.remediation.remediation_quality import run_office_remediation_with_gates

RULE_NAME = "Contrast"
TARGET_CONTRAST_RATIO: Final[float] = 7.0
P_NS: Final[str] = "http://schemas.openxmlformats.org/presentationml/2006/main"
A_NS: Final[str] = "http://schemas.openxmlformats.org/drawingml/2006/main"
REL_NS: Final[str] = "http://schemas.openxmlformats.org/package/2006/relationships"
PPTX_NS: Final[dict[str, str]] = {"p": P_NS, "a": A_NS, "rel": REL_NS}
FALLBACK_PLACEHOLDER_TYPES: Final[set[str]] = {"title", "ctrTitle", "subTitle", "body", "obj", "dt", "ftr", "sldNum"}
PPTX_PRESET_COLORS: Final[dict[str, str]] = {
    "black": "000000",
    "white": "FFFFFF",
}


def supports(path: Path, item: dict[str, object]) -> bool:
    del item
    return path.suffix.lower() in {".docx", ".pptx"}


def _luminance_channel(value: int) -> float:
    srgb = value / 255.0
    return srgb / 12.92 if srgb <= 0.03928 else ((srgb + 0.055) / 1.055) ** 2.4


def _hex_luminance(hex_color: str) -> float:
    red = int(hex_color[0:2], 16)
    green = int(hex_color[2:4], 16)
    blue = int(hex_color[4:6], 16)
    return 0.2126 * _luminance_channel(red) + 0.7152 * _luminance_channel(green) + 0.0722 * _luminance_channel(blue)


def contrast_ratio(hex_color: str, background_hex: str) -> float:
    foreground_luminance = _hex_luminance(hex_color)
    background_luminance = _hex_luminance(background_hex)
    lighter = max(foreground_luminance, background_luminance)
    darker = min(foreground_luminance, background_luminance)
    return (lighter + 0.05) / (darker + 0.05)


def _is_hex_color(value: str | None) -> bool:
    return isinstance(value, str) and len(value) == 6 and all(ch in "0123456789ABCDEFabcdef" for ch in value)


def _darken_preserving_hue(hex_color: str, background_hex: str = "FFFFFF") -> str:
    color = hex_color.upper()
    if contrast_ratio(color, background_hex) >= TARGET_CONTRAST_RATIO:
        return color
    red = int(color[0:2], 16)
    green = int(color[2:4], 16)
    blue = int(color[4:6], 16)
    for step in range(95, 4, -5):
        scale = step / 100.0
        candidate = f"{round(red * scale):02X}{round(green * scale):02X}{round(blue * scale):02X}"
        if contrast_ratio(candidate, background_hex) >= TARGET_CONTRAST_RATIO:
            return candidate
    return f"{round(red * 0.05):02X}{round(green * 0.05):02X}{round(blue * 0.05):02X}"


def _is_neutral_color(hex_color: str) -> bool:
    red = int(hex_color[0:2], 16)
    green = int(hex_color[2:4], 16)
    blue = int(hex_color[4:6], 16)
    return max(red, green, blue) - min(red, green, blue) <= 12


def _apply_luminance_transforms(hex_color: str, lum_mod: int | None, lum_off: int | None) -> str:
    red = int(hex_color[0:2], 16) / 255.0
    green = int(hex_color[2:4], 16) / 255.0
    blue = int(hex_color[4:6], 16) / 255.0
    hue, lightness, saturation = colorsys.rgb_to_hls(red, green, blue)
    if lum_mod is not None:
        lightness *= lum_mod / 100000.0
    if lum_off is not None:
        lightness += lum_off / 100000.0
    lightness = min(max(lightness, 0.0), 1.0)
    out_red, out_green, out_blue = colorsys.hls_to_rgb(hue, lightness, saturation)
    return f"{round(out_red * 255):02X}{round(out_green * 255):02X}{round(out_blue * 255):02X}"


def _resolve_scheme_color_node(node: ET.Element, theme_colors: dict[str, str]) -> str | None:
    resolved = theme_colors.get(node.get("val", ""))
    if not isinstance(resolved, str) or not _is_hex_color(resolved):
        return None
    lum_mod_node = node.find("./a:lumMod", PPTX_NS)
    lum_off_node = node.find("./a:lumOff", PPTX_NS)
    lum_mod = int(lum_mod_node.get("val", "0")) if lum_mod_node is not None else None
    lum_off = int(lum_off_node.get("val", "0")) if lum_off_node is not None else None
    if lum_mod is None and lum_off is None:
        return resolved.upper()
    return _apply_luminance_transforms(resolved.upper(), lum_mod, lum_off)


def _contrast_safe_replacement(hex_color: str, theme_dark: str | None = None, background_hex: str = "FFFFFF") -> str:
    color = hex_color.upper()
    if contrast_ratio(color, background_hex) >= TARGET_CONTRAST_RATIO:
        return color
    if theme_dark and _is_hex_color(theme_dark):
        themed = theme_dark.upper()
        if _is_neutral_color(color) and contrast_ratio(themed, background_hex) >= TARGET_CONTRAST_RATIO:
            return themed
    return _darken_preserving_hue(color, background_hex)


def _replace_hex(match: re.Match[str], background_hex: str = "FFFFFF", theme_dark: str | None = None) -> str:
    original = match.group("hex")
    if not _is_hex_color(original):
        return match.group(0)
    updated = _contrast_safe_replacement(original.upper(), theme_dark, background_hex)
    if updated == original.upper():
        return match.group(0)
    return match.group(0).replace(original, updated, 1)


def _highlight_background_hex(xml_fragment: str) -> str | None:
    match = re.search(r"<a:highlight>\s*<a:srgbClr\b[^>]*\bval=\"([0-9A-Fa-f]{6})\"", xml_fragment)
    if match and _is_hex_color(match.group(1)):
        return match.group(1).upper()
    return None


def _darken_docx_xml(xml_text: str, background_hex: str = "FFFFFF") -> tuple[str, int]:
    pattern = re.compile(
        r"(<w:rPr\b[^>]*>.*?<w:color\b[^>]*\bw:val=\")(?P<hex>[0-9A-Fa-f]{6})(\"[^>]*(?:/>|>.*?</w:color>).*?</w:rPr>)",
        re.DOTALL,
    )
    changed = 0

    def repl(match: re.Match[str]) -> str:
        nonlocal changed
        replaced = _replace_hex(match, background_hex=background_hex)
        if replaced != match.group(0):
            changed += 1
        return replaced

    return pattern.sub(repl, xml_text), changed


def _darken_pptx_xml(xml_text: str, background_hex: str = "FFFFFF", theme_dark: str | None = None) -> tuple[str, int]:
    pattern = re.compile(
        r"(<a:(?:rPr|defRPr|endParaRPr)\b[^>]*>.*?<a:solidFill>\s*<a:srgbClr\b[^>]*\bval=\")(?P<hex>[0-9A-Fa-f]{6})(\"[^>]*/>.*?</a:solidFill>.*?</a:(?:rPr|defRPr|endParaRPr)>)",
        re.DOTALL,
    )
    changed = 0

    def repl(match: re.Match[str]) -> str:
        nonlocal changed
        effective_background = _highlight_background_hex(match.group(0)) or background_hex
        replaced = _replace_hex(match, background_hex=effective_background, theme_dark=theme_dark)
        if replaced != match.group(0):
            changed += 1
        return replaced

    return pattern.sub(repl, xml_text), changed


def _darken_pptx_scheme_xml(xml_text: str, theme_colors: dict[str, str], background_hex: str = "FFFFFF", theme_dark: str | None = None) -> tuple[str, int]:
    pattern = re.compile(
        r"(?P<prefix><a:(?:rPr|defRPr|endParaRPr)\b[^>]*>.*?)"
        r"(?P<fill><a:solidFill>\s*<a:schemeClr\b[^>]*\bval=\"(?P<scheme>[^\"]+)\"[^>]*(?:/>|>.*?</a:schemeClr>)\s*</a:solidFill>)"
        r"(?P<suffix>.*?</a:(?:rPr|defRPr|endParaRPr)>)",
        re.DOTALL,
    )
    changed = 0

    def repl(match: re.Match[str]) -> str:
        nonlocal changed
        resolved = theme_colors.get(match.group("scheme"), "")
        if not _is_hex_color(resolved):
            return match.group(0)
        effective_background = _highlight_background_hex(match.group(0)) or background_hex
        replacement = _contrast_safe_replacement(resolved, theme_dark, effective_background)
        if replacement == resolved.upper():
            return match.group(0)
        changed += 1
        return match.group("prefix") + f'<a:solidFill><a:srgbClr val="{replacement}" /></a:solidFill>' + match.group("suffix")

    return pattern.sub(repl, xml_text), changed


def _darken_pptx_preset_xml(xml_text: str, background_hex: str = "FFFFFF", theme_dark: str | None = None) -> tuple[str, int]:
    pattern = re.compile(
        r"(?P<prefix><a:(?:rPr|defRPr|endParaRPr)\b[^>]*>.*?)"
        r"(?P<fill><a:solidFill>\s*<a:prstClr\b[^>]*\bval=\"(?P<preset>[^\"]+)\"[^>]*(?:/>|>.*?</a:prstClr>)\s*</a:solidFill>)"
        r"(?P<suffix>.*?</a:(?:rPr|defRPr|endParaRPr)>)",
        re.DOTALL,
    )
    changed = 0

    def repl(match: re.Match[str]) -> str:
        nonlocal changed
        resolved = PPTX_PRESET_COLORS.get(match.group("preset"), "")
        if not _is_hex_color(resolved):
            return match.group(0)
        effective_background = _highlight_background_hex(match.group(0)) or background_hex
        replacement = _contrast_safe_replacement(resolved, theme_dark, effective_background)
        if replacement == resolved.upper():
            return match.group(0)
        changed += 1
        return match.group("prefix") + f'<a:solidFill><a:srgbClr val="{replacement}" /></a:solidFill>' + match.group("suffix")

    return pattern.sub(repl, xml_text), changed


def _darken_pptx_bullet_xml(xml_text: str, theme_colors: dict[str, str], background_hex: str = "FFFFFF", theme_dark: str | None = None) -> tuple[str, int]:
    srgb_pattern = re.compile(r"(<a:buClr>\s*<a:srgbClr\b[^>]*\bval=\")(?P<hex>[0-9A-Fa-f]{6})(\"[^>]*/?>.*?</a:buClr>)", re.DOTALL)
    scheme_pattern = re.compile(r"(<a:buClr>\s*)<a:schemeClr\b[^>]*\bval=\"(?P<scheme>[^\"]+)\"[^>]*(?:/>|>.*?</a:schemeClr>)(\s*</a:buClr>)", re.DOTALL)
    changed = 0

    def replace_srgb(match: re.Match[str]) -> str:
        nonlocal changed
        replaced = _replace_hex(match, background_hex=background_hex, theme_dark=theme_dark)
        if replaced != match.group(0):
            changed += 1
        return replaced

    updated = srgb_pattern.sub(replace_srgb, xml_text)

    def replace_scheme(match: re.Match[str]) -> str:
        nonlocal changed
        resolved = theme_colors.get(match.group("scheme"), "")
        if not _is_hex_color(resolved):
            return match.group(0)
        replacement = _contrast_safe_replacement(resolved, theme_dark, background_hex)
        if replacement == resolved.upper():
            return match.group(0)
        changed += 1
        return f'{match.group(1)}<a:srgbClr val="{replacement}" />{match.group(3)}'

    updated = scheme_pattern.sub(replace_scheme, updated)
    return updated, changed


def _xml_root(xml_text: str) -> ET.Element | None:
    try:
        return ET.fromstring(xml_text)
    except ET.ParseError:
        return None


def _wrapper_namespace_declarations(xml_text: str) -> str:
    root_open_match = re.search(r"<(?!\?xml\b)[^>]+>", xml_text)
    declarations: dict[str, str] = {
        "xmlns:p": P_NS,
        "xmlns:a": A_NS,
    }
    if root_open_match:
        for key, value in re.findall(r'(xmlns(?::[A-Za-z_][\w.-]*)?)="([^"]+)"', root_open_match.group(0)):
            declarations[key] = value
    return " ".join(f'{key}="{value}"' for key, value in declarations.items())


def _resolve_zip_target(base_member: str, target: str) -> str:
    base_path = PurePosixPath(base_member).parent
    resolved = (base_path / target).as_posix()
    normalized: list[str] = []
    for part in resolved.split("/"):
        if part in {"", "."}:
            continue
        if part == "..":
            if normalized:
                normalized.pop()
            continue
        normalized.append(part)
    return "/".join(normalized)


def _source_member_from_rels(rels_member: str) -> str:
    rels_path = PurePosixPath(rels_member)
    parent_parts = list(rels_path.parts[:-1])
    if parent_parts and parent_parts[-1] == "_rels":
        parent_parts = parent_parts[:-1]
    filename = rels_path.name
    if filename.endswith(".rels"):
        filename = filename[:-5]
    return PurePosixPath(*parent_parts, filename).as_posix()


def _load_theme_colors(theme_xml: str | None) -> dict[str, str]:
    if not theme_xml:
        return {}
    root = _xml_root(theme_xml)
    if root is None:
        return {}
    colors: dict[str, str] = {}
    for name in ("dk1", "lt1", "dk2", "lt2", "accent1", "accent2", "accent3", "accent4", "accent5", "accent6", "hlink", "folHlink"):
        node = root.find(f".//a:clrScheme/a:{name}", PPTX_NS)
        if node is None:
            continue
        srgb = node.find("a:srgbClr", PPTX_NS)
        if srgb is not None and _is_hex_color(srgb.get("val")):
            colors[name] = srgb.get("val", "").upper()
    return colors


def _apply_master_clr_map(theme_colors: dict[str, str], master_xml: str | None) -> dict[str, str]:
    if not master_xml:
        return theme_colors
    root = _xml_root(master_xml)
    if root is None:
        return theme_colors
    clr_map = root.find(".//p:clrMap", PPTX_NS)
    if clr_map is None:
        return theme_colors
    resolved_colors = dict(theme_colors)
    for alias in ("bg1", "tx1", "bg2", "tx2", "accent1", "accent2", "accent3", "accent4", "accent5", "accent6", "hlink", "folHlink"):
        mapped_name = clr_map.get(alias)
        if not mapped_name:
            continue
        resolved = theme_colors.get(mapped_name)
        if isinstance(resolved, str) and _is_hex_color(resolved):
            resolved_colors[alias] = resolved.upper()
    return resolved_colors


def _extract_color_from_text_props(node: ET.Element, theme_colors: dict[str, str]) -> str | None:
    for tag_name in ("rPr", "defRPr", "endParaRPr"):
        for text_prop in node.findall(f".//a:{tag_name}", PPTX_NS):
            srgb = text_prop.find("./a:solidFill/a:srgbClr", PPTX_NS)
            if srgb is not None and _is_hex_color(srgb.get("val")):
                return srgb.get("val", "").upper()
            scheme = text_prop.find("./a:solidFill/a:schemeClr", PPTX_NS)
            if scheme is not None:
                resolved = _resolve_scheme_color_node(scheme, theme_colors)
                if resolved:
                    return resolved
    return None


def _extract_direct_fill_color(node: ET.Element, theme_colors: dict[str, str]) -> str | None:
    srgb = node.find("./a:solidFill/a:srgbClr", PPTX_NS)
    if srgb is not None and _is_hex_color(srgb.get("val")):
        return srgb.get("val", "").upper()
    scheme = node.find("./a:solidFill/a:schemeClr", PPTX_NS)
    if scheme is not None:
        resolved = _resolve_scheme_color_node(scheme, theme_colors)
        if resolved:
            return resolved
    return None


def _extract_background_fill_color(node: ET.Element, theme_colors: dict[str, str]) -> str | None:
    srgb = node.find(".//p:bg/p:bgPr/a:solidFill/a:srgbClr", PPTX_NS)
    if srgb is not None and _is_hex_color(srgb.get("val")):
        return srgb.get("val", "").upper()
    scheme = node.find(".//p:bg/p:bgPr/a:solidFill/a:schemeClr", PPTX_NS)
    if scheme is not None:
        resolved = _resolve_scheme_color_node(scheme, theme_colors)
        if resolved:
            return resolved
    return None


def _placeholder_type(shape: ET.Element) -> str | None:
    placeholder = shape.find("./p:nvSpPr/p:nvPr/p:ph", PPTX_NS)
    if placeholder is None:
        return None
    return placeholder.get("type", "body")


def _shape_text_props_have_fill(shape: ET.Element) -> bool:
    for tag_name in ("rPr", "defRPr", "endParaRPr"):
        for text_prop in shape.findall(f".//a:{tag_name}", PPTX_NS):
            if text_prop.find("./a:solidFill", PPTX_NS) is not None:
                return True
    return False


def _shape_text_props_missing_fill(shape: ET.Element) -> bool:
    for tag_name in ("rPr", "defRPr", "endParaRPr"):
        for text_prop in shape.findall(f".//a:{tag_name}", PPTX_NS):
            if text_prop.find("./a:solidFill", PPTX_NS) is None:
                return True
    return False


def _table_cell_text_props_missing_fill(cell: ET.Element) -> bool:
    for tag_name in ("rPr", "defRPr", "endParaRPr"):
        for text_prop in cell.findall(f".//a:{tag_name}", PPTX_NS):
            if text_prop.find("./a:solidFill", PPTX_NS) is None:
                return True
    return False


def _load_relationship_target(rels_xml: str | None, relationship_type_suffix: str) -> str | None:
    if not rels_xml:
        return None
    root = _xml_root(rels_xml)
    if root is None:
        return None
    for relationship in root.findall(".//rel:Relationship", PPTX_NS):
        rel_type = relationship.get("Type", "")
        if rel_type.endswith(relationship_type_suffix):
            return relationship.get("Target")
    return None


def _master_style_color(master_xml: str | None, placeholder_type: str, theme_colors: dict[str, str]) -> str | None:
    if not master_xml:
        return None
    root = _xml_root(master_xml)
    if root is None:
        return None
    style_name = "bodyStyle"
    if placeholder_type in {"title", "ctrTitle", "subTitle"}:
        style_name = "titleStyle"
    elif placeholder_type not in {"body", "obj"}:
        style_name = "otherStyle"
    style_node = root.find(f".//p:{style_name}", PPTX_NS)
    if style_node is None:
        return None
    return _extract_color_from_text_props(style_node, theme_colors)


def _layout_placeholder_colors(layout_xml: str | None, master_xml: str | None, theme_colors: dict[str, str]) -> dict[str, str]:
    colors: dict[str, str] = {}
    if layout_xml:
        root = _xml_root(layout_xml)
        if root is not None:
            for shape in root.findall(".//p:sp", PPTX_NS):
                placeholder_type = _placeholder_type(shape)
                if placeholder_type is None or placeholder_type in colors:
                    continue
                color = _extract_color_from_text_props(shape, theme_colors)
                if color:
                    colors[placeholder_type] = color
    for placeholder_type in ("title", "ctrTitle", "subTitle", "body", "obj"):
        if placeholder_type not in colors:
            master_color = _master_style_color(master_xml, placeholder_type, theme_colors)
            if master_color:
                colors[placeholder_type] = master_color
    return colors


def _slide_background_color(slide_xml: str | None, layout_xml: str | None, master_xml: str | None, theme_colors: dict[str, str]) -> str:
    for xml_text in (slide_xml, layout_xml, master_xml):
        if not xml_text:
            continue
        root = _xml_root(xml_text)
        if root is None:
            continue
        fill_color = _extract_background_fill_color(root, theme_colors)
        if fill_color:
            return fill_color
    return theme_colors.get("lt1", "FFFFFF")


def _shape_background_color(shape: ET.Element, slide_background_hex: str, theme_colors: dict[str, str]) -> str:
    shape_props = shape.find("./p:spPr", PPTX_NS)
    if shape_props is None:
        return slide_background_hex
    fill_color = _extract_direct_fill_color(shape_props, theme_colors)
    if fill_color:
        return fill_color
    return slide_background_hex


def _inject_fill_into_text_props(xml_text: str, replacement_hex: str) -> tuple[str, int]:
    changed = 0
    fill_markup = f'<a:solidFill><a:srgbClr val="{replacement_hex}" /></a:solidFill>'

    def replace_self_closing(match: re.Match[str]) -> str:
        nonlocal changed
        changed += 1
        return f"<a:{match.group('tag')}{match.group('attrs')}>{fill_markup}</a:{match.group('tag')}>"

    def replace_container(match: re.Match[str]) -> str:
        nonlocal changed
        body = match.group("body")
        if "<a:solidFill>" in body:
            return match.group(0)
        changed += 1
        return f"<a:{match.group('tag')}{match.group('attrs')}>{fill_markup}{body}</a:{match.group('tag')}>"

    updated = re.sub(r"<a:(?P<tag>rPr|defRPr|endParaRPr)\b(?P<attrs>[^>]*)\s*/>", replace_self_closing, xml_text)
    updated = re.sub(
        r"<a:(?P<tag>rPr|defRPr|endParaRPr)\b(?P<attrs>[^>]*)>(?P<body>.*?)</a:(?P=tag)>",
        replace_container,
        updated,
        flags=re.DOTALL,
    )
    return updated, changed


def _table_cell_background_color(cell: ET.Element, slide_background_hex: str, theme_colors: dict[str, str]) -> str:
    cell_props = cell.find("./a:tcPr", PPTX_NS)
    if cell_props is None:
        return slide_background_hex
    fill_color = _extract_direct_fill_color(cell_props, theme_colors)
    if fill_color:
        return fill_color
    return slide_background_hex


def _apply_inherited_pptx_placeholder_fills(slide_xml: str, layout_colors: dict[str, str], slide_background_hex: str, theme_colors: dict[str, str], theme_dark: str | None) -> tuple[str, int]:
    changed = 0
    shape_pattern = re.compile(r"<p:sp\b.*?</p:sp>", re.DOTALL)
    wrapper_namespaces = _wrapper_namespace_declarations(slide_xml)

    def replace_shape(match: re.Match[str]) -> str:
        nonlocal changed
        shape_xml = match.group(0)
        wrapper_root = _xml_root(f"<root {wrapper_namespaces}>{shape_xml}</root>")
        if wrapper_root is None or len(wrapper_root) == 0:
            return shape_xml
        placeholder_type = _placeholder_type(wrapper_root[0])
        if placeholder_type is None:
            return shape_xml
        background_hex = _shape_background_color(wrapper_root[0], slide_background_hex, theme_colors)
        slide_has_fill = _shape_text_props_have_fill(wrapper_root[0])
        slide_has_missing_fill = _shape_text_props_missing_fill(wrapper_root[0])
        inherited_color = layout_colors.get(placeholder_type)
        if not inherited_color or contrast_ratio(inherited_color, background_hex) >= TARGET_CONTRAST_RATIO:
            if (
                placeholder_type in FALLBACK_PLACEHOLDER_TYPES
                and (not slide_has_fill or slide_has_missing_fill)
                and theme_dark
                and contrast_ratio(theme_dark, background_hex) >= TARGET_CONTRAST_RATIO
            ):
                updated_shape_xml, injected = _inject_fill_into_text_props(shape_xml, theme_dark)
                changed += injected
                return updated_shape_xml if injected else shape_xml
            return shape_xml
        replacement = _contrast_safe_replacement(inherited_color, theme_dark, background_hex)
        updated_shape_xml, injected = _inject_fill_into_text_props(shape_xml, replacement)
        changed += injected
        return updated_shape_xml if injected else shape_xml

    return shape_pattern.sub(replace_shape, slide_xml), changed


def _apply_explicit_pptx_shape_fills(slide_xml: str, slide_background_hex: str, theme_colors: dict[str, str], theme_dark: str | None) -> tuple[str, int]:
    changed = 0
    shape_pattern = re.compile(r"<p:sp\b.*?</p:sp>", re.DOTALL)
    wrapper_namespaces = _wrapper_namespace_declarations(slide_xml)

    def replace_shape(match: re.Match[str]) -> str:
        nonlocal changed
        shape_xml = match.group(0)
        wrapper_root = _xml_root(f"<root {wrapper_namespaces}>{shape_xml}</root>")
        if wrapper_root is None or len(wrapper_root) == 0:
            return shape_xml
        shape_root = wrapper_root[0]
        background_hex = _shape_background_color(shape_root, slide_background_hex, theme_colors)
        updated_shape_xml, local_changed = _darken_pptx_xml(shape_xml, background_hex=background_hex, theme_dark=theme_dark)
        updated_shape_xml, preset_changed = _darken_pptx_preset_xml(updated_shape_xml, background_hex=background_hex, theme_dark=theme_dark)
        local_changed += preset_changed
        updated_shape_xml, scheme_changed = _darken_pptx_scheme_xml(updated_shape_xml, theme_colors, background_hex=background_hex, theme_dark=theme_dark)
        local_changed += scheme_changed
        updated_shape_xml, bullet_changed = _darken_pptx_bullet_xml(updated_shape_xml, theme_colors, background_hex=background_hex, theme_dark=theme_dark)
        local_changed += bullet_changed
        if (
            theme_dark
            and _shape_text_props_have_fill(shape_root)
            and _shape_text_props_missing_fill(shape_root)
            and contrast_ratio(theme_dark, background_hex) >= TARGET_CONTRAST_RATIO
        ):
            updated_shape_xml, injected = _inject_fill_into_text_props(updated_shape_xml, theme_dark)
            local_changed += injected
        changed += local_changed
        return updated_shape_xml

    return shape_pattern.sub(replace_shape, slide_xml), changed


def _apply_explicit_pptx_table_cell_fills(slide_xml: str, slide_background_hex: str, theme_colors: dict[str, str], theme_dark: str | None) -> tuple[str, int]:
    changed = 0
    cell_pattern = re.compile(r"<a:tc\b.*?</a:tc>", re.DOTALL)
    wrapper_namespaces = _wrapper_namespace_declarations(slide_xml)

    def replace_cell(match: re.Match[str]) -> str:
        nonlocal changed
        cell_xml = match.group(0)
        wrapper_root = _xml_root(f"<root {wrapper_namespaces}>{cell_xml}</root>")
        if wrapper_root is None or len(wrapper_root) == 0:
            return cell_xml
        background_hex = _table_cell_background_color(wrapper_root[0], slide_background_hex, theme_colors)
        updated_cell_xml, local_changed = _darken_pptx_xml(cell_xml, background_hex=background_hex, theme_dark=theme_dark)
        updated_cell_xml, preset_changed = _darken_pptx_preset_xml(updated_cell_xml, background_hex=background_hex, theme_dark=theme_dark)
        local_changed += preset_changed
        updated_cell_xml, scheme_changed = _darken_pptx_scheme_xml(updated_cell_xml, theme_colors, background_hex=background_hex, theme_dark=theme_dark)
        local_changed += scheme_changed
        updated_cell_xml, bullet_changed = _darken_pptx_bullet_xml(updated_cell_xml, theme_colors, background_hex=background_hex, theme_dark=theme_dark)
        local_changed += bullet_changed
        if (
            theme_dark
            and _table_cell_text_props_missing_fill(wrapper_root[0])
            and contrast_ratio(theme_dark, background_hex) >= TARGET_CONTRAST_RATIO
        ):
            updated_cell_xml, injected = _inject_fill_into_text_props(updated_cell_xml, theme_dark)
            local_changed += injected
        changed += local_changed
        return updated_cell_xml

    return cell_pattern.sub(replace_cell, slide_xml), changed


def remediate_docx_contrast(input_path: Path, output_path: Path) -> dict[str, object]:
    def mutator(src: Path, dst: Path) -> dict[str, object]:
        with zipfile.ZipFile(src, "r") as archive:
            original_xml = archive.read("word/document.xml").decode("utf-8")
        updated_xml, changes = _darken_docx_xml(original_xml)
        rewrite_zip_member_bytes(src, dst, {"word/document.xml": updated_xml.encode("utf-8")})
        return {
            "title_set": False,
            "language_updates": 0,
            "image_descriptions_added": 0,
            "table_header_updates": 0,
            "contrast_updates": changes,
        }

    return run_office_remediation_with_gates(input_path, output_path, mutator)


def remediate_pptx_contrast(input_path: Path, output_path: Path) -> dict[str, object]:
    def mutator(src: Path, dst: Path) -> dict[str, object]:
        with zipfile.ZipFile(src, "r") as archive:
            zip_text: dict[str, str] = {}
            for name in archive.namelist():
                if name.endswith(".xml") or name.endswith(".rels"):
                    try:
                        zip_text[name] = archive.read(name).decode("utf-8")
                    except UnicodeDecodeError:
                        continue
            member_updates: dict[str, bytes] = {}
            contrast_updates = 0
            theme_xml = zip_text.get("ppt/theme/theme1.xml")
            theme_colors = _load_theme_colors(theme_xml)
            theme_dark = theme_colors.get("dk1")
            for name in archive.namelist():
                if name.startswith("ppt/slides/slide") and name.endswith(".xml"):
                    original_xml = zip_text.get(name, archive.read(name).decode("utf-8"))
                    rels_name = name.replace("ppt/slides/", "ppt/slides/_rels/") + ".rels"
                    layout_target = _load_relationship_target(zip_text.get(rels_name), "/slideLayout")
                    layout_name = _resolve_zip_target(_source_member_from_rels(rels_name), layout_target) if layout_target else None
                    layout_xml = zip_text.get(layout_name) if layout_name else None
                    master_xml = zip_text.get("ppt/slideMasters/slideMaster1.xml")
                    if layout_name:
                        layout_rels_name = layout_name.replace("ppt/slideLayouts/", "ppt/slideLayouts/_rels/") + ".rels"
                        master_target = _load_relationship_target(zip_text.get(layout_rels_name), "/slideMaster")
                        if master_target:
                            master_name = _resolve_zip_target(_source_member_from_rels(layout_rels_name), master_target)
                            master_xml = zip_text.get(master_name, master_xml)
                            master_rels_name = master_name.replace("ppt/slideMasters/", "ppt/slideMasters/_rels/") + ".rels"
                            theme_target = _load_relationship_target(zip_text.get(master_rels_name), "/theme")
                            if theme_target:
                                theme_name = _resolve_zip_target(_source_member_from_rels(master_rels_name), theme_target)
                                theme_xml = zip_text.get(theme_name, theme_xml)
                                theme_colors = _load_theme_colors(theme_xml)
                                theme_dark = theme_colors.get("dk1", theme_dark)
                    theme_colors = _apply_master_clr_map(theme_colors, master_xml)
                    layout_colors = _layout_placeholder_colors(layout_xml, master_xml, theme_colors)
                    slide_background_hex = _slide_background_color(original_xml, layout_xml, master_xml, theme_colors)
                    updated_xml, changed = _apply_explicit_pptx_shape_fills(original_xml, slide_background_hex, theme_colors, theme_dark)
                    updated_xml, table_changed = _apply_explicit_pptx_table_cell_fills(updated_xml, slide_background_hex, theme_colors, theme_dark)
                    changed += table_changed
                    updated_xml, inherited_changed = _apply_inherited_pptx_placeholder_fills(updated_xml, layout_colors, slide_background_hex, theme_colors, theme_dark)
                    changed += inherited_changed
                    if changed:
                        member_updates[name] = updated_xml.encode("utf-8")
                        contrast_updates += changed
        rewrite_zip_member_bytes(src, dst, member_updates)
        return {
            "title_set": False,
            "language_updates": 0,
            "image_descriptions_added": 0,
            "table_header_updates": 0,
            "contrast_updates": contrast_updates,
        }

    return run_office_remediation_with_gates(input_path, output_path, mutator)


def apply_issue(
    input_path: Path,
    output_path: Path,
    item: dict[str, object],
    services: dict[str, object],
    options: dict[str, object],
) -> dict[str, object]:
    del item, services, options
    if input_path.suffix.lower() == ".docx":
        return remediate_docx_contrast(input_path, output_path)
    return remediate_pptx_contrast(input_path, output_path)
