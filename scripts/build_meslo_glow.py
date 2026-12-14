#!/usr/bin/env python3
"""
Reproducible builder for the 16-face Meslo Glow font family (Apache-2.0, derived from Meslo LG v1.2.1).

Built for Zed v1.32+ native color-font (`sbix` RGBA) rendering:
- Vector faces (full Unicode, zero glow — protects all other installed Zed themes & terminals):
    Regular    (CSS 400)
    Italic     (CSS 400i)
    Bold       (CSS 700)
    BoldItalic (CSS 700i)
- String face (full Unicode + exact-SQL OpenType GSUB calt auto-bolding at ~520):
    SQL        (CSS 455, usWeightClass=455)
- Full-color two-tone RGBA sbix neon glow faces (hidden 460..495 weight slots; exact canonical core +
  transparent obsidian moat + saturated neon outer bloom):
    ShimmerBlue        (CSS 460)  - #55A2FF core / #4299FF halo (operators, brackets, punctuation)
    ShimmerRedItalic   (CSS 460i) - #FF5266 core / #FF3745 halo (emphasis)
    SubtleYellow       (CSS 465)  - #FEF998 core / #FFEB6D halo (inline code, escapes, regex)
    SubtleYellowItalic (CSS 465i) - #FEF998 core / #FFEB6D halo (attributes, decorators, pseudo)
    BalancedAmber      (CSS 470)  - #FFD088 core / #FFB85F halo (types, modules, namespaces, enums)
    SubtleRedItalic    (CSS 470i) - #FF5266 core / #FF3745 halo (special variables)
    StrongPinkDecl     (CSS 450)  - #FF83A8 core / #FF627B halo (keyword.declaration; GSUB calt const -> #55A2FF)
    StrongPink         (CSS 475)  - #FF83A8 core / #FF627B halo (keywords, imports; GSUB calt modifiers -> #55A2FF)
    StrongRed          (CSS 480)  - #FF5266 core / #FF3745 halo (numbers)
    StrongCoral        (CSS 485)  - #FF876D core / #FF664A halo (builtin types, strong emphasis)
    StrongYellow       (CSS 490)  - #FEF998 core / #FFEB6D halo (booleans, builtin constants/functions)
    WidestTeal         (CSS 495)  - #72E7CC core / #65FFBC halo (functions, headings, tags, list markers)

Run with:
    uv run --with numpy --with scipy --with pillow --with fonttools \\
        python3 scripts/build_meslo_glow.py <meslo_dir> <out_dir>
"""
import array
from concurrent.futures import ProcessPoolExecutor
import copy
import io
import math
import pathlib
import string
import struct
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont, newTable
from fontTools.ttLib.tables import ttProgram
from fontTools.ttLib.tables._g_l_y_f import GlyphCoordinates
from fontTools.ttLib.tables.sbixGlyph import Glyph as SbixGlyph
from fontTools.ttLib.tables.sbixStrike import Strike

FAMILY = "Meslo Glow"
VERSION = "1.300"
STRIKES = [24, 26, 28, 30, 32, 36, 48]
SQL_BOLD_T = 0.40

# Curated exact SQL keywords & functions for GSUB calt on SQL (strings).
SQL_KEYWORDS = sorted(set([
    "SELECT", "FROM", "WHERE", "JOIN", "INNER", "LEFT", "RIGHT", "FULL", "OUTER", "CROSS",
    "NATURAL", "ON", "USING", "AND", "OR", "NOT", "IN", "IS", "NULL", "TRUE", "FALSE",
    "AS", "BY", "ORDER", "GROUP", "HAVING", "LIMIT", "OFFSET", "FETCH", "FIRST", "NEXT",
    "ROWS", "ONLY", "ASC", "DESC", "NULLS", "LAST", "DISTINCT", "ALL", "UNION", "INTERSECT",
    "EXCEPT", "WITH", "RECURSIVE", "LATERAL", "VALUES", "INSERT", "INTO", "UPDATE", "SET",
    "DELETE", "RETURNING", "CONFLICT", "DO", "NOTHING", "EXCLUDED", "MERGE", "MATCHED",
    "CASE", "WHEN", "THEN", "ELSE", "END", "EXISTS", "BETWEEN", "LIKE", "ILIKE", "SIMILAR",
    "ANY", "SOME", "CAST", "FILTER", "OVER", "PARTITION", "WINDOW", "RANGE", "UNBOUNDED",
    "PRECEDING", "FOLLOWING", "CURRENT", "ROW", "QUALIFY",
    "COUNT", "SUM", "AVG", "MIN", "MAX", "COALESCE", "NULLIF", "GREATEST", "LEAST",
    "BOOL_OR", "BOOL_AND", "ARRAY_AGG", "STRING_AGG", "JSON_AGG", "JSONB_AGG", "UNNEST",
    "ROW_NUMBER", "RANK", "DENSE_RANK", "LAG", "LEAD", "NOW", "EXTRACT", "DATE_TRUNC",
    "LOWER", "UPPER", "TRIM", "LENGTH", "CONCAT", "SUBSTRING", "REPLACE", "ROUND", "ABS",
    "FLOOR", "CEIL", "GENERATE_SERIES", "CURRENT_TIMESTAMP", "CURRENT_DATE",
    "CREATE", "ALTER", "DROP", "TRUNCATE", "TABLE", "VIEW", "MATERIALIZED", "INDEX",
    "SCHEMA", "SEQUENCE", "TYPE", "ENUM", "TRIGGER", "FUNCTION", "PROCEDURE", "RETURNS",
    "CONSTRAINT", "PRIMARY", "FOREIGN", "KEY", "REFERENCES", "UNIQUE", "CHECK", "DEFAULT",
    "GENERATED", "ALWAYS", "IDENTITY", "STORED", "CASCADE", "RESTRICT", "ACTION", "NO",
    "ADD", "COLUMN", "RENAME", "TO", "IF", "TEMP", "TEMPORARY",
    "BEGIN", "COMMIT", "ROLLBACK", "SAVEPOINT", "EXPLAIN", "ANALYZE", "VACUUM", "GRANT",
    "REVOKE", "LOCK", "SHARE", "NOWAIT", "SKIP", "LOCKED",
    "INTEGER", "BIGINT", "SMALLINT", "BOOLEAN", "TEXT", "TIMESTAMP", "INTERVAL",
    "NUMERIC", "DECIMAL", "VARCHAR", "JSONB", "BYTEA", "TIMESTAMPTZ",
]))

# Modifier keywords rebalanced from StrongPink (#FF83A8) to ShimmerBlue (#55A2FF)
# via GSUB calt contextual alternates, matching Blade Runner JetBrains' KeywordBalanceHighlightingPass.
# Kept strictly disjoint from Go keywords so Go stays 100% untouched.
MODIFIER_KEYWORDS = sorted(set([
    "public", "private", "protected", "static",
    "readonly", "abstract", "override",
    "declare", "export", "final",
    "extern", "virtual", "volatile",
    "constexpr", "consteval", "constinit", "inline", "explicit", "mutable", "noexcept", "friend", "typename",
    "internal", "sealed", "partial", "out", "params", "required",
]))

# Declaration-scoped modifier keywords (TypeScript/JS @keyword.declaration -> CSS 450).
# Allows TypeScript `const` to turn ShimmerBlue while Go/Rust `const` (@keyword -> CSS 475) stays StrongPink.
DECL_MODIFIER_KEYWORDS = ["const"]

# Obsidian moat painted underneath the outer halo (core OVER halo OVER obsidian_moat).
# Invisible on #141A28 non-diff backgrounds (exact identity over #141A28), while carving crisp
# stroke separation on tinted diff backgrounds (#20C8B022 added, #EE085026 deleted, etc.).
BG_MOAT_HEX = "#141A28"
PAINTED_MOAT_R = 0.050
PAINTED_MOAT_K = 2.25
PAINTED_MOAT_ALPHA = 0.90

# ShimmerBlue alternate glyph style for GSUB calt modifier swaps.
MOD_ALT_STYLE = (0.055, 1.80, 0.190, 0.295, "#55A2FF", "#4299FF")

# Tighter-radius peak-matched halo geometry + Zed v1.32 two-tone RGBA colors, painted #141A28 diff moat, and modifier swaps.
# (filename, subfamily, ps_name, weight, is_italic, moat_r, moat_k, outer_r, outer_gain, pad_u, core_hex, halo_hex, mod_keywords)
GLOW_SPECS = [
    ("MesloGlow-StrongPinkDecl.ttf",     "Strong Pink Decl",     "MesloGlow-StrongPinkDecl",     450, False, 0.080, 2.65, 0.335, 0.730, 3000, "#FF83A8", "#FF627B", DECL_MODIFIER_KEYWORDS),
    ("MesloGlow-ShimmerBlue.ttf",        "Shimmer Blue",         "MesloGlow-ShimmerBlue",        460, False, 0.055, 1.80, 0.190, 0.295, 1650, "#55A2FF", "#4299FF", ()),
    ("MesloGlow-ShimmerRedItalic.ttf",   "Shimmer Red Italic",   "MesloGlow-ShimmerRedItalic",   460, True,  0.055, 1.80, 0.190, 0.295, 1650, "#FF5266", "#FF3745", ()),
    ("MesloGlow-SubtleYellow.ttf",       "Subtle Yellow",        "MesloGlow-SubtleYellow",       465, False, 0.065, 2.60, 0.255, 0.435, 2600, "#FEF998", "#FFEB6D", ()),
    ("MesloGlow-SubtleYellowItalic.ttf", "Subtle Yellow Italic", "MesloGlow-SubtleYellowItalic", 465, True,  0.065, 2.60, 0.255, 0.435, 2600, "#FEF998", "#FFEB6D", ()),
    ("MesloGlow-BalancedAmber.ttf",      "Balanced Amber",       "MesloGlow-BalancedAmber",      470, False, 0.075, 2.80, 0.295, 0.575, 2800, "#FFD088", "#FFB85F", ()),
    ("MesloGlow-SubtleRedItalic.ttf",    "Subtle Red Italic",    "MesloGlow-SubtleRedItalic",    470, True,  0.065, 2.60, 0.255, 0.435, 2600, "#FF5266", "#FF3745", ()),
    ("MesloGlow-StrongPink.ttf",         "Strong Pink",          "MesloGlow-StrongPink",         475, False, 0.080, 2.65, 0.335, 0.730, 3000, "#FF83A8", "#FF627B", MODIFIER_KEYWORDS),
    ("MesloGlow-StrongRed.ttf",          "Strong Red",           "MesloGlow-StrongRed",          480, False, 0.080, 2.65, 0.335, 0.730, 3000, "#FF5266", "#FF3745", ()),
    ("MesloGlow-StrongCoral.ttf",        "Strong Coral",         "MesloGlow-StrongCoral",        485, False, 0.080, 2.65, 0.335, 0.730, 3000, "#FF876D", "#FF664A", ()),
    ("MesloGlow-StrongYellow.ttf",       "Strong Yellow",        "MesloGlow-StrongYellow",       490, False, 0.080, 2.65, 0.335, 0.730, 3000, "#FEF998", "#FFEB6D", ()),
    ("MesloGlow-WidestTeal.ttf",         "Widest Teal",          "MesloGlow-WidestTeal",         495, False, 0.075, 2.25, 0.350, 1.045, 3600, "#72E7CC", "#65FFBC", ()),
]



# Hard readability invariant ceilings at 24ppem (12pt @2x Retina).
# Prevents tightening `outer_r` without scaling `outer_gain` from silently spiking halo brightness.
# Keys are tier prefixes matching GLOW_SPECS subfamily names -> (max_single_glyph_peak, max_dense_word_peak, min_moat_k).
HALO_PEAK_CEILINGS = {
    "Shimmer":  (0.080, 0.100, 1.70),
    "Subtle":   (0.085, 0.125, 2.40),
    "Balanced": (0.088, 0.140, 2.50),
    "Strong":   (0.092, 0.155, 2.40),
    "Widest":   (0.130, 0.225, 2.00),
}


def verify_halo_invariants(src_reg: pathlib.Path) -> None:
    """Fail fast if any glow tier exceeds single-glyph or dense-word ('CASE') halo alpha ceilings."""
    from PIL import ImageDraw, ImageFont

    if PAINTED_MOAT_ALPHA < 0.85:
        raise ValueError(f"PAINTED_MOAT_ALPHA={PAINTED_MOAT_ALPHA} fell below 0.85 readability floor")

    ppem = 24
    font = ImageFont.truetype(str(src_reg), ppem)

    def raster(text: str, w: int) -> np.ndarray:
        im = Image.new("L", (w, 80), 0)
        ImageDraw.Draw(im).text((32, 26), text, font=font, fill=255)
        return np.asarray(im, dtype=np.float32) / 255.0

    core_single = raster("E", 80)
    core_word = raster("CASE", 160)

    def measure_peak(core: np.ndarray, mr: float, mk: float, or_: float, og: float) -> float:
        cloud = np.clip(gaussian_filter(core, sigma=ppem * or_, mode="constant", cval=0.0) * og, 0.0, 1.0)
        moat = np.clip(gaussian_filter(core, sigma=ppem * mr, mode="constant", cval=0.0) * mk, 0.0, 1.0)
        halo = cloud * (1.0 - moat)
        return float(halo[core < 0.05].max())

    checked = set()
    failures = []
    for spec in GLOW_SPECS:
        subfam, mr, mk, or_, og = spec[1], spec[5], spec[6], spec[7], spec[8]
        tier = subfam.split()[0]
        if tier in checked:
            continue
        checked.add(tier)
        max_single, max_word, min_mk = HALO_PEAK_CEILINGS[tier]
        p_single = measure_peak(core_single, mr, mk, or_, og)
        p_word = measure_peak(core_word, mr, mk, or_, og)
        if mk < min_mk:
            failures.append(f"{tier}: moat_k={mk:.2f} < {min_mk:.2f}")
        if p_single > max_single:
            failures.append(f"{tier}: single-glyph peak={p_single:.3f} > ceiling {max_single:.3f}")
        if p_word > max_word:
            failures.append(f"{tier}: dense-word ('CASE') peak={p_word:.3f} > ceiling {max_word:.3f}")
        print(
            f"Invariant OK {tier:9s}: moat_k={mk:.2f} (>={min_mk:.2f}) | "
            f"single={p_single:.3f} (<={max_single:.3f}) | word={p_word:.3f} (<={max_word:.3f})"
        )

    # Also verify MOD_ALT_STYLE stays within Shimmer ceiling
    mmr, mmk, mor, mog = MOD_ALT_STYLE[:4]
    max_s, max_w, min_mk = HALO_PEAK_CEILINGS["Shimmer"]
    ms = measure_peak(core_single, mmr, mmk, mor, mog)
    mw = measure_peak(core_word, mmr, mmk, mor, mog)
    if mmk < min_mk or ms > max_s or mw > max_w:
        failures.append(f"MOD_ALT_STYLE: moat_k={mmk:.2f}, single={ms:.3f}, word={mw:.3f}")

    if failures:
        raise SystemExit("HALO INVARIANT GATE FAILED:\n  " + "\n  ".join(failures))


def hex_to_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def set_names(font: TTFont, family: str, subfamily: str, ps_name: str, weight: int, is_italic: bool = False):
    name_tbl = font["name"]
    full_name = family if subfamily == "Regular" else f"{family} {subfamily}"
    updates = {
        0: (
            "Copyright © 2026 Jonah (alibi85). Modified from Meslo LG v1.2.1 "
            "(Copyright © 2009-2013 André Berg), Apple Inc. (2009), "
            "Tavmjong Bah (2006), and Bitstream, Inc. (2003)."
        ),
        1: family,
        2: subfamily,
        3: f"{VERSION};GLOW;{ps_name}",
        4: full_name,
        5: f"Version {VERSION}",
        6: ps_name,
        10: (
            "Meslo Glow is modified from Meslo LG v1.2.1 (based on Apple Menlo / "
            "DejaVu / Bitstream Vera) to add full-color optical neon glow sbix bitmap "
            "strikes and SQL keyword GSUB contextual alternates for macOS."
        ),
        13: "Licensed under the Apache License, Version 2.0 (modified from Meslo LG v1.2.1).",
        14: "https://www.apache.org/licenses/LICENSE-2.0",
        16: family,
        17: subfamily,
    }
    name_tbl.names = [n for n in name_tbl.names if n.nameID not in updates and n.nameID < 256]
    for nid, val in updates.items():
        name_tbl.setName(val, nid, 3, 1, 0x409)
        name_tbl.setName(val, nid, 1, 0, 0)

    os2 = font["OS/2"]
    os2.usWeightClass = weight
    head = font["head"]
    if is_italic:
        os2.fsSelection = (os2.fsSelection & ~0x40) | 0x01
        head.macStyle |= 0x02
    else:
        os2.fsSelection &= ~0x01
        head.macStyle &= ~0x02

    if weight == 700:
        os2.fsSelection = (os2.fsSelection & ~0x40) | 0x20
        head.macStyle |= 0x01
    elif weight == 400 and not is_italic:
        os2.fsSelection = (os2.fsSelection & ~0x21) | 0x40
        head.macStyle &= ~0x03
    else:
        os2.fsSelection &= ~0x60
        head.macStyle &= ~0x01

    if "gasp" in font and font["gasp"].version == 0:
        font["gasp"].version = 1

    for drop in ("DSIG", "meta", "morx", "feat", "hdmx", "LTSH", "VDMX", "FFTM"):
        if drop in font:
            del font[drop]


def expand_glyf_bbox(font, glyf_tbl, hmtx_tbl, gn: str, pad_u: int):
    g = glyf_tbl[gn]
    g.recalcBounds(glyf_tbl)
    if g.numberOfContours == 0:
        return 0, 0
    if g.isComposite():
        gs = font.getGlyphSet()
        pen = TTGlyphPen(gs)
        gs[gn].draw(pen)
        g = pen.glyph()
        glyf_tbl[gn] = g
        g.recalcBounds(glyf_tbl)

    upm = font["head"].unitsPerEm
    mult = max(2, (pad_u + max(abs(g.xMin), abs(g.yMin)) + upm - 1) // upm)
    new_xmin = -mult * upm
    new_ymin = -mult * upm
    new_xmax = max(g.xMax + pad_u, (mult + 1) * upm)
    new_ymax = max(g.yMax + pad_u, (mult + 1) * upm)

    coords = list(g.coordinates)
    flags = list(g.flags)
    end_pts = list(g.endPtsOfContours)

    coords.append((new_xmin, new_ymin))
    flags.append(1)
    end_pts.append(len(coords) - 1)

    coords.append((new_xmax, new_ymax))
    flags.append(1)
    end_pts.append(len(coords) - 1)

    g.coordinates = GlyphCoordinates(coords)
    g.flags = array.array("B", flags)
    g.endPtsOfContours = end_pts
    g.numberOfContours = len(end_pts)
    g.program = ttProgram.Program()
    g.recalcBounds(glyf_tbl)

    adv, _ = hmtx_tbl[gn]
    hmtx_tbl[gn] = (adv, g.xMin)
    return g.xMin, g.yMin


def make_rgba_glow_png(px_bytes: bytes, cw: int, ch: int, ox: int, oy: int, ppem: int,
                       moat_r: float, moat_k: float, outer_r: float, outer_gain: float,
                       core_rgb: tuple[int, int, int], halo_rgb: tuple[int, int, int],
                       adv_px: int = 0, is_italic: bool = False):
    core = np.frombuffer(px_bytes, dtype=np.uint8).reshape((ch, cw)).astype(np.float32) / 255.0
    if core.max() == 0.0:
        return None

    cloud = np.clip(gaussian_filter(core, sigma=ppem * outer_r, mode="constant", cval=0.0) * outer_gain, 0.0, 1.0)
    if moat_k > 0.0:
        moat = np.clip(gaussian_filter(core, sigma=ppem * moat_r, mode="constant", cval=0.0) * moat_k, 0.0, 1.0)
        halo = cloud * (1.0 - moat)
    else:
        halo = cloud

    cr, cg, cb = core_rgb
    hr, hg, hb = halo_rgb

    # Porter-Duff "halo over painted_moat(#141A28)", clipped to the glyph cell on the left
    # so glyph i+1 never clips glyph i's already-rendered core stroke in left-to-right drawing.
    if PAINTED_MOAT_ALPHA > 0.0 and moat_k > 0.0 and adv_px > 0:
        pm_raw = np.clip(
            gaussian_filter(core, sigma=max(0.4, ppem * PAINTED_MOAT_R), mode="constant", cval=0.0) * PAINTED_MOAT_K,
            0.0,
            1.0,
        )
        a_m = np.clip(pm_raw * PAINTED_MOAT_ALPHA, 0.0, 1.0)
        x_lo = max(0, ox - 1)
        if is_italic:
            _, ink_xs = np.nonzero(core > 0.05)
            ink_hi = int(ink_xs.max()) + 2 if len(ink_xs) else ox + adv_px + 1
            x_hi = min(cw, max(ox + adv_px + 1, ink_hi))
        else:
            x_hi = min(cw, ox + adv_px + 1)
        cell_mask = np.zeros((ch, cw), dtype=np.float32)
        cell_mask[:, x_lo:x_hi] = 1.0
        a_m = a_m * cell_mask

        mr, mg, mb = hex_to_rgb(BG_MOAT_HEX)
        a_hm = np.clip(halo + a_m * (1.0 - halo), 0.0, 1.0)
        denom_hm = np.where(a_hm > 1e-6, a_hm, 1.0)
        r_hm = (hr * halo + mr * a_m * (1.0 - halo)) / denom_hm
        g_hm = (hg * halo + mg * a_m * (1.0 - halo)) / denom_hm
        b_hm = (hb * halo + mb * a_m * (1.0 - halo)) / denom_hm
    else:
        a_hm = halo
        r_hm = np.full((ch, cw), hr, dtype=np.float32)
        g_hm = np.full((ch, cw), hg, dtype=np.float32)
        b_hm = np.full((ch, cw), hb, dtype=np.float32)

    a_out = np.clip(core + a_hm * (1.0 - core), 0.0, 1.0)
    alpha_u8 = np.round(a_out * 255.0).astype(np.uint8)
    ys, xs = np.nonzero(alpha_u8)
    if len(ys) == 0:
        return None
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    x0, x1 = int(xs.min()), int(xs.max()) + 1

    core_c = core[y0:y1, x0:x1]
    a_hm_c = a_hm[y0:y1, x0:x1]
    r_hm_c = r_hm[y0:y1, x0:x1]
    g_hm_c = g_hm[y0:y1, x0:x1]
    b_hm_c = b_hm[y0:y1, x0:x1]
    a_c = a_out[y0:y1, x0:x1]
    a_u8 = alpha_u8[y0:y1, x0:x1]
    h, w = a_u8.shape

    # Porter-Duff "core over (halo over painted_moat)": exact canonical core color + saturated neon halo
    w_hm = a_hm_c * (1.0 - core_c)
    denom = np.where(a_c > 1e-6, a_c, 1.0)
    r = np.round(np.clip((cr * core_c + r_hm_c * w_hm) / denom, 0.0, 255.0)).astype(np.uint8)
    g = np.round(np.clip((cg * core_c + g_hm_c * w_hm) / denom, 0.0, 255.0)).astype(np.uint8)
    b = np.round(np.clip((cb * core_c + b_hm_c * w_hm) / denom, 0.0, 255.0)).astype(np.uint8)

    zero_mask = (a_u8 == 0)
    r[zero_mask] = 0
    g[zero_mask] = 0
    b[zero_mask] = 0

    rgba = np.stack([r, g, b, a_u8], axis=-1)
    buf = io.BytesIO()
    Image.fromarray(rgba, "RGBA").save(buf, format="PNG", optimize=True, compress_level=9)

    bl_x = x0 - ox
    bl_y = oy - y1
    return buf.getvalue(), bl_x, bl_y, w, h


def load_raster_blob(bin_path: pathlib.Path, src_font: TTFont):
    raw = bin_path.read_bytes()
    src_order = src_font.getGlyphOrder()
    pos = 0
    num_strikes, num_gids = struct.unpack_from("<II", raw, pos)
    pos += 8
    strikes_by_name = {}
    all_names = set()
    for _ in range(num_strikes):
        (ppem,) = struct.unpack_from("<I", raw, pos)
        pos += 4
        gmap = {}
        for _ in range(num_gids):
            gid, cw, ch, ox, oy = struct.unpack_from("<Iiiii", raw, pos)
            pos += 20
            px = raw[pos:pos + cw * ch]
            pos += cw * ch
            gname = src_order[gid]
            gmap[gname] = (cw, ch, ox, oy, px)
            all_names.add(gname)
        strikes_by_name[ppem] = gmap
    return strikes_by_name, sorted(all_names)


def build_sbix_weight_task(args):
    (src_ttf_str, blob_path_str, out_ttf_str, subfamily, ps_name, weight, is_italic,
     moat_r, moat_k, outer_r, outer_gain, pad_u, core_hex, halo_hex, mod_keywords) = args
    src_ttf = pathlib.Path(src_ttf_str)
    out_ttf = pathlib.Path(out_ttf_str)
    strikes_by_name, target_gnames = load_raster_blob(pathlib.Path(blob_path_str), TTFont(src_ttf))
    core_rgb = hex_to_rgb(core_hex)
    halo_rgb = hex_to_rgb(halo_hex)

    font = TTFont(src_ttf)
    strip_tbls = ("cvt ", "fpgm", "prep", "morx", "feat", "hdmx", "LTSH", "VDMX", "FFTM") if mod_keywords else ("cvt ", "fpgm", "prep")
    for tbl in strip_tbls:
        if tbl in font:
            del font[tbl]
    set_names(font, FAMILY, subfamily, ps_name, weight, is_italic=is_italic)

    upm = font["head"].unitsPerEm
    glyph_order = list(font.getGlyphOrder())
    glyf_tbl = font["glyf"]
    hmtx_tbl = font["hmtx"]
    target_set = set(target_gnames) & set(glyph_order)

    expanded_min = {}
    for gn in target_set:
        expanded_min[gn] = expand_glyf_bbox(font, glyf_tbl, hmtx_tbl, gn, pad_u)

    mod_chars = sorted(set("".join(mod_keywords))) if mod_keywords else []
    mod_map = {}
    for ch in mod_chars:
        mod_gn = f"{ch}.mod"
        glyph_order.append(mod_gn)
        glyf_tbl[mod_gn] = copy.deepcopy(glyf_tbl[ch])
        hmtx_tbl[mod_gn] = hmtx_tbl[ch]
        expanded_min[mod_gn] = expanded_min[ch]
        mod_map[mod_gn] = ch
    if mod_chars:
        font.setGlyphOrder(glyph_order)

    mod_mr, mod_mk, mod_or, mod_og, mod_core_hex, mod_halo_hex = MOD_ALT_STYLE
    mod_core_rgb = hex_to_rgb(mod_core_hex)
    mod_halo_rgb = hex_to_rgb(mod_halo_hex)

    sbix = newTable("sbix")
    sbix.version = 1
    sbix.flags = 1

    for ppem in STRIKES:
        gmap = strikes_by_name[ppem]
        strike = Strike()
        strike.ppem = ppem
        strike.resolution = 72
        strike.glyphs = {}

        for gn in glyph_order:
            sg = SbixGlyph(gn)
            if gn in target_set:
                cw, ch, ox, oy, px = gmap[gn]
                adv_u, _ = hmtx_tbl[gn]
                adv_px = int(round(adv_u * ppem / upm))
                res = make_rgba_glow_png(
                    px, cw, ch, ox, oy, ppem,
                    moat_r, moat_k, outer_r, outer_gain,
                    core_rgb, halo_rgb,
                    adv_px=adv_px, is_italic=is_italic,
                )
            elif gn in mod_map:
                base_gn = mod_map[gn]
                cw, ch, ox, oy, px = gmap[base_gn]
                adv_u, _ = hmtx_tbl[gn]
                adv_px = int(round(adv_u * ppem / upm))
                res = make_rgba_glow_png(
                    px, cw, ch, ox, oy, ppem,
                    mod_mr, mod_mk, mod_or, mod_og,
                    mod_core_rgb, mod_halo_rgb,
                    adv_px=adv_px, is_italic=is_italic,
                )
            else:
                res = None
            if res is not None:
                png_bytes, bl_x, bl_y, _, _ = res
                g_xmin_u, g_ymin_u = expanded_min[gn]
                g_xmin_px = round(g_xmin_u * ppem / upm)
                g_ymin_px = round(g_ymin_u * ppem / upm)
                sg.originOffsetX = int(bl_x - g_xmin_px)
                sg.originOffsetY = int(bl_y - g_ymin_px)
                sg.graphicType = "png "
                sg.imageData = png_bytes
            strike.glyphs[gn] = sg
        sbix.strikes[ppem] = strike

    font["sbix"] = sbix

    if mod_keywords:
        uppers = list(string.ascii_uppercase)
        lowers = list(string.ascii_lowercase)
        digits = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
        word_chars = uppers + lowers + digits + ["underscore"] + [f"{ch}.mod" for ch in mod_chars]
        lines = [
            "languagesystem DFLT dflt;",
            "languagesystem latn dflt;",
            f"@WORD = [{' '.join(word_chars)}];",
            "lookup to_mod {",
        ]
        for ch in mod_chars:
            lines.append(f"    sub {ch} by {ch}.mod;")
        lines.append("} to_mod;")
        lines.append("lookup mod_keywords {")
        for kw in sorted(mod_keywords, key=lambda s: (-len(s), s)):
            gseq = list(kw)
            marked = " ".join(f"{g}'" for g in gseq)
            lookups = " ".join(f"{g}' lookup to_mod" for g in gseq)
            lines.append(f"    ignore sub @WORD {marked};")
            lines.append(f"    ignore sub {marked} @WORD;")
            lines.append(f"    sub {lookups};")
        lines.append("} mod_keywords;")
        lines.append("feature calt { lookup mod_keywords; } calt;")
        addOpenTypeFeaturesFromString(font, "\n".join(lines))

    font.save(out_ttf)
    extra = f", calt {len(mod_keywords)} mods" if mod_keywords else ""
    return f"Saved glow   {out_ttf.name:34s} (usWeight={weight:3d}{'i' if is_italic else ' '}, {core_hex}/{halo_hex}, {out_ttf.stat().st_size / 1024:6.1f} KB{extra})"


def split_contours(glyph):
    coords = list(glyph.coordinates)
    flags = [f & 1 for f in glyph.flags]
    contours = []
    start = 0
    for end in glyph.endPtsOfContours:
        contours.append((coords[start:end + 1], flags[start:end + 1]))
        start = end + 1
    return contours


def join_contours(glyph_template, contours):
    g = copy.deepcopy(glyph_template)
    coords, flags, ends = [], [], []
    for c_pts, c_fl in contours:
        coords.extend((round(x), round(y)) for x, y in c_pts)
        flags.extend(c_fl)
        ends.append(len(coords) - 1)
    g.coordinates = GlyphCoordinates(coords)
    g.flags = array.array("B", flags)
    g.endPtsOfContours = ends
    g.numberOfContours = len(ends)
    g.program = ttProgram.Program()
    return g


def resample_contour(pts, n):
    m = len(pts)
    if m == 0:
        return [(0.0, 0.0)] * n
    seg = [math.hypot(pts[(i + 1) % m][0] - pts[i][0], pts[(i + 1) % m][1] - pts[i][1]) for i in range(m)]
    total = sum(seg)
    if total == 0:
        return [pts[0]] * n
    cum = [0.0]
    for s in seg:
        cum.append(cum[-1] + s)
    out = []
    j = 0
    for k in range(n):
        d = (k / n) * total
        while j < m - 1 and cum[j + 1] < d:
            j += 1
        span = seg[j]
        frac = 0.0 if span == 0 else (d - cum[j]) / span
        x0, y0 = pts[j]
        x1, y1 = pts[(j + 1) % m]
        out.append((x0 + (x1 - x0) * frac, y0 + (y1 - y0) * frac))
    return out


def align_cycle(a, b):
    n = len(a)
    best_s, best_d = 0, float("inf")
    for s in range(n):
        d = sum((a[i][0] - b[(i + s) % n][0]) ** 2 + (a[i][1] - b[(i + s) % n][1]) ** 2 for i in range(n))
        if d < best_d:
            best_d, best_s = d, s
    return [b[(i + best_s) % n] for i in range(n)]


def interpolate_glyph(f_reg, f_bld, name, t):
    gr = f_reg["glyf"][name]
    gb = f_bld["glyf"][name]
    cr = split_contours(gr)
    cb = split_contours(gb)
    if len(cr) != len(cb):
        return copy.deepcopy(gr)

    out_contours = []
    for (pr, fr_), (pb, fb_) in zip(cr, cb):
        if len(pr) == len(pb) and fr_ == fb_:
            pb_al = align_cycle(pr, pb)
            interp_pts = [(ax + (bx - ax) * t, ay + (by - ay) * t) for (ax, ay), (bx, by) in zip(pr, pb_al)]
            out_contours.append((interp_pts, fr_))
            continue

        if len(pr) != len(pb):
            n = max(len(pr), len(pb), 48)
            pr_s = resample_contour(pr, n)
            pb_s = align_cycle(pr_s, resample_contour(pb, n))
            interp_pts = [(ax + (bx - ax) * t, ay + (by - ay) * t) for (ax, ay), (bx, by) in zip(pr_s, pb_s)]
            out_contours.append((interp_pts, [1] * n))
            continue

        pb_al = align_cycle(pr, pb)
        interp_pts = [(ax + (bx - ax) * t, ay + (by - ay) * t) for (ax, ay), (bx, by) in zip(pr, pb_al)]
        out_contours.append((interp_pts, fr_))
    return join_contours(gr, out_contours)


def build_vector_weight(src_ttf: pathlib.Path, out_ttf: pathlib.Path,
                        subfamily: str, ps_name: str, weight: int, is_italic: bool = False):
    font = TTFont(src_ttf)
    set_names(font, FAMILY, subfamily, ps_name, weight, is_italic=is_italic)
    font.save(out_ttf)
    print(f"Saved vector {out_ttf.name:34s} (usWeight={weight:3d}, {out_ttf.stat().st_size / 1024:6.1f} KB)")


def build_sql_keyword_string_weight(src_reg: pathlib.Path, src_bold: pathlib.Path, out_ttf: pathlib.Path,
                                    subfamily: str, ps_name: str, weight: int):
    font = TTFont(src_reg)
    f_bld = TTFont(src_bold)
    for tbl in ("morx", "feat", "hdmx", "LTSH", "VDMX", "FFTM"):
        if tbl in font:
            del font[tbl]

    glyph_order = list(font.getGlyphOrder())
    glyf_r = font["glyf"]
    hmtx_r = font["hmtx"]
    hmtx_b = f_bld["hmtx"]
    uppers = list(string.ascii_uppercase)
    lowers = list(string.ascii_lowercase)
    digits = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]

    for ch in uppers + ["underscore"]:
        g_i = interpolate_glyph(font, f_bld, ch, SQL_BOLD_T)
        b_name = f"{ch}.bold"
        glyph_order.append(b_name)
        glyf_r[b_name] = g_i
        adv_r, lsb_r = hmtx_r[ch]
        _, lsb_b = hmtx_b[ch]
        hmtx_r[b_name] = (adv_r, round(lsb_r + (lsb_b - lsb_r) * SQL_BOLD_T))

    font.setGlyphOrder(glyph_order)

    word_chars = uppers + lowers + digits + ["underscore"] + [f"{ch}.bold" for ch in uppers + ["underscore"]]
    lines = [
        "languagesystem DFLT dflt;",
        "languagesystem latn dflt;",
        f"@WORD = [{' '.join(word_chars)}];",
        "lookup to_bold {",
    ]
    for ch in uppers + ["underscore"]:
        lines.append(f"    sub {ch} by {ch}.bold;")
    lines.append("} to_bold;")
    lines.append("lookup sql_keywords {")
    for kw in sorted(SQL_KEYWORDS, key=lambda s: (-len(s), s)):
        gseq = ["underscore" if c == "_" else c for c in kw]
        marked = " ".join(f"{g}'" for g in gseq)
        lookups = " ".join(f"{g}' lookup to_bold" for g in gseq)
        lines.append(f"    ignore sub @WORD {marked};")
        lines.append(f"    ignore sub {marked} @WORD;")
        lines.append(f"    sub {lookups};")
    lines.append("} sql_keywords;")
    lines.append("feature calt { lookup sql_keywords; } calt;")

    addOpenTypeFeaturesFromString(font, "\n".join(lines))
    set_names(font, FAMILY, subfamily, ps_name, weight, is_italic=False)
    font.save(out_ttf)
    gsub_kb = len(font.getTableData("GSUB")) / 1024
    print(f"Saved calt   {out_ttf.name:34s} (usWeight={weight:3d}, {out_ttf.stat().st_size / 1024:6.1f} KB, {len(SQL_KEYWORDS)} SQL kws / GSUB {gsub_kb:.1f} KB)")


def resolve_src_font(src_dir: pathlib.Path, suffix: str) -> pathlib.Path:
    for prefix in ("MesloLGS", "MesloGlow"):
        p = src_dir / f"{prefix}-{suffix}.ttf"
        if p.exists():
            return p
    raise FileNotFoundError(f"Could not find MesloLGS-{suffix}.ttf or MesloGlow-{suffix}.ttf in {src_dir}")


def main():
    check_only = "--check-only" in sys.argv
    args = [a for a in sys.argv[1:] if a != "--check-only"]
    if check_only:
        src_dir = pathlib.Path(args[0]).resolve() if args else (pathlib.Path(__file__).resolve().parent.parent / "fonts")
        verify_halo_invariants(resolve_src_font(src_dir, "Regular"))
        return

    if len(args) != 2:
        print("Usage: build_meslo_glow.py [--check-only] <src_meslo_dir> <out_fonts_dir>")
        sys.exit(1)

    src_dir = pathlib.Path(args[0]).resolve()
    out_dir = pathlib.Path(args[1]).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    src_reg = resolve_src_font(src_dir, "Regular")
    verify_halo_invariants(src_reg)
    src_it = resolve_src_font(src_dir, "Italic")
    src_bld = resolve_src_font(src_dir, "Bold")
    src_bi = resolve_src_font(src_dir, "BoldItalic")
    swift_src = pathlib.Path(__file__).resolve().parent / "rasterize_gids.swift"

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = pathlib.Path(tmp)
        rast_bin = tmp_dir / "rasterize_gids"
        subprocess.run(["swiftc", "-O", str(swift_src), "-o", str(rast_bin)], check=True)

        ppem_arg = ",".join(str(p) for p in STRIKES)
        blob_reg = tmp_dir / "reg.bin"
        blob_it = tmp_dir / "it.bin"
        subprocess.run([str(rast_bin), str(src_reg), str(blob_reg), ppem_arg], check=True)
        subprocess.run([str(rast_bin), str(src_it), str(blob_it), ppem_arg], check=True)

        build_vector_weight(src_reg, out_dir / "MesloGlow-Regular.ttf",    "Regular",     "MesloGlow-Regular",    400, False)
        build_vector_weight(src_it,  out_dir / "MesloGlow-Italic.ttf",     "Italic",      "MesloGlow-Italic",     400, True)
        build_vector_weight(src_bld, out_dir / "MesloGlow-Bold.ttf",       "Bold",        "MesloGlow-Bold",       700, False)
        build_vector_weight(src_bi,  out_dir / "MesloGlow-BoldItalic.ttf", "Bold Italic", "MesloGlow-BoldItalic", 700, True)

        build_sql_keyword_string_weight(
            src_reg, src_bld, out_dir / "MesloGlow-SQL.ttf",
            "SQL", "MesloGlow-SQL", 455,
        )

        tasks = []
        for (fname, subfam, ps, weight, is_it, mr, mk, or_, og, pad_u, core_hex, halo_hex, mod_kws) in GLOW_SPECS:
            src_f = src_it if is_it else src_reg
            blob_f = blob_it if is_it else blob_reg
            tasks.append((
                str(src_f), str(blob_f), str(out_dir / fname),
                subfam, ps, weight, is_it, mr, mk, or_, og, pad_u, core_hex, halo_hex, tuple(mod_kws),
            ))

        with ProcessPoolExecutor() as pool:
            for msg in pool.map(build_sbix_weight_task, tasks):
                print(msg)

    total = sum(p.stat().st_size for p in out_dir.glob("MesloGlow-*.ttf"))
    count = len(list(out_dir.glob("MesloGlow-*.ttf")))
    print(f"\nTotal across {count} faces: {total / (1024 * 1024):.2f} MB")


if __name__ == "__main__":
    main()
