#!/usr/bin/env python3
"""
Reproducible builder for the 12-face Meslo Glow font family (Apache-2.0, derived from Meslo LG v1.2.1).

Produces:
- Vector faces (full Unicode, zero glow — protects all other installed Zed themes):
    Regular    (CSS 400)
    Italic     (CSS 400i)
    Bold       (CSS 700)
    BoldItalic (CSS 700i)
- String face (full Unicode + exact-SQL OpenType GSUB calt auto-bolding at ~520):
    SQL            (CSS 455, usWeightClass=455)
- Multi-tier sbix neon glow faces (hidden 455..490 weight slots so non-glow fonts fall back to Regular 400 on macOS and Medium 500 / Regular 400 on Windows/Linux, and no other theme triggers glow):
    Shimmer        (CSS 460, usWeightClass=460) - tight shimmer (operators & brackets)
    ShimmerItalic  (CSS 460i)                   - tight italic shimmer (emphasis)
    Subtle         (CSS 465, usWeightClass=465) - subtle bloom (escapes, regex, inline code)
    SubtleItalic   (CSS 465i)                   - subtle italic bloom (attributes, special variables)
    Balanced       (CSS 470, usWeightClass=470) - balanced bloom (custom types & modules)
    Strong         (CSS 475, usWeightClass=475) - strong crisp bloom (keywords, builtins, numbers)
    Widest         (CSS 490, usWeightClass=490) - widest prominent bloom (functions, methods, headings)

Run with:
    uv run --with numpy --with scipy --with pillow --with fonttools \\
        python3 scripts/build_meslo_glow.py <meslo_dir> <out_dir>
"""
import array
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
VERSION = "1.200"
STRIKES = [24, 26, 28, 30, 32, 36, 48]
SQL_BOLD_T = 0.40

# Curated exact SQL keywords & functions for GSUB calt on SQL (strings).
# Excludes common non-SQL programming acronyms (ID, API, JSON, HTTP, UTC, URL, USD, UUID, OK, EOF, etc.)
# so regular log/error/format strings stay untouched while embedded SQL reads cleanly.
SQL_KEYWORDS = sorted(set([
    # Core DML & query clauses
    "SELECT", "FROM", "WHERE", "JOIN", "INNER", "LEFT", "RIGHT", "FULL", "OUTER", "CROSS",
    "NATURAL", "ON", "USING", "AND", "OR", "NOT", "IN", "IS", "NULL", "TRUE", "FALSE",
    "AS", "BY", "ORDER", "GROUP", "HAVING", "LIMIT", "OFFSET", "FETCH", "FIRST", "NEXT",
    "ROWS", "ONLY", "ASC", "DESC", "NULLS", "LAST", "DISTINCT", "ALL", "UNION", "INTERSECT",
    "EXCEPT", "WITH", "RECURSIVE", "LATERAL", "VALUES", "INSERT", "INTO", "UPDATE", "SET",
    "DELETE", "RETURNING", "CONFLICT", "DO", "NOTHING", "EXCLUDED", "MERGE", "MATCHED",
    # Expressions, predicates & window clauses
    "CASE", "WHEN", "THEN", "ELSE", "END", "EXISTS", "BETWEEN", "LIKE", "ILIKE", "SIMILAR",
    "ANY", "SOME", "CAST", "FILTER", "OVER", "PARTITION", "WINDOW", "RANGE", "UNBOUNDED",
    "PRECEDING", "FOLLOWING", "CURRENT", "ROW", "QUALIFY",
    # Common SQL functions & aggregates
    "COUNT", "SUM", "AVG", "MIN", "MAX", "COALESCE", "NULLIF", "GREATEST", "LEAST",
    "BOOL_OR", "BOOL_AND", "ARRAY_AGG", "STRING_AGG", "JSON_AGG", "JSONB_AGG", "UNNEST",
    "ROW_NUMBER", "RANK", "DENSE_RANK", "LAG", "LEAD", "NOW", "EXTRACT", "DATE_TRUNC",
    "LOWER", "UPPER", "TRIM", "LENGTH", "CONCAT", "SUBSTRING", "REPLACE", "ROUND", "ABS",
    "FLOOR", "CEIL", "GENERATE_SERIES", "CURRENT_TIMESTAMP", "CURRENT_DATE",
    # DDL & constraints
    "CREATE", "ALTER", "DROP", "TRUNCATE", "TABLE", "VIEW", "MATERIALIZED", "INDEX",
    "SCHEMA", "SEQUENCE", "TYPE", "ENUM", "TRIGGER", "FUNCTION", "PROCEDURE", "RETURNS",
    "CONSTRAINT", "PRIMARY", "FOREIGN", "KEY", "REFERENCES", "UNIQUE", "CHECK", "DEFAULT",
    "GENERATED", "ALWAYS", "IDENTITY", "STORED", "CASCADE", "RESTRICT", "ACTION", "NO",
    "ADD", "COLUMN", "RENAME", "TO", "IF", "TEMP", "TEMPORARY",
    # Transactions, locking & diagnostics
    "BEGIN", "COMMIT", "ROLLBACK", "SAVEPOINT", "RELEASE", "TRANSACTION", "ISOLATION",
    "LEVEL", "FOR", "SHARE", "NOWAIT", "SKIP", "LOCKED", "LOCAL", "EXPLAIN", "ANALYZE",
    # Common SQL types & temporal keywords
    "INTERVAL", "TIMESTAMP", "ZONE", "BOOLEAN", "INTEGER", "BIGINT", "SMALLINT",
    "NUMERIC", "DECIMAL", "VARCHAR", "JSONB", "BYTEA", "TIMESTAMPTZ",
]))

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
            "DejaVu / Bitstream Vera) to add optical neon glow sbix bitmap strikes "
            "and SQL keyword GSUB contextual alternates for macOS."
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


def make_la_glow_png(px_bytes: bytes, cw: int, ch: int, ox: int, oy: int, ppem: int,
                     moat_r: float, moat_k: float, outer_r: float, outer_gain: float):
    core = np.frombuffer(px_bytes, dtype=np.uint8).reshape((ch, cw)).astype(np.float32) / 255.0
    if core.max() == 0.0:
        return None

    cloud = np.clip(gaussian_filter(core, sigma=ppem * outer_r, mode="constant", cval=0.0) * outer_gain, 0.0, 1.0)
    if moat_k > 0.0:
        moat = np.clip(gaussian_filter(core, sigma=ppem * moat_r, mode="constant", cval=0.0) * moat_k, 0.0, 1.0)
        halo = cloud * (1.0 - moat)
    else:
        halo = cloud

    alpha_u8 = np.round(np.clip(core + halo * (1.0 - core), 0.0, 1.0) * 255.0).astype(np.uint8)
    ys, xs = np.nonzero(alpha_u8)
    if len(ys) == 0:
        return None
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    cropped = alpha_u8[y0:y1, x0:x1]
    h, w = cropped.shape

    la = np.empty((h, w, 2), dtype=np.uint8)
    la[:, :, 0] = 255
    la[:, :, 1] = cropped
    buf = io.BytesIO()
    Image.fromarray(la, "LA").save(buf, format="PNG", optimize=True, compress_level=9)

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


def build_sbix_weight(src_ttf: pathlib.Path, strikes_by_name: dict, target_gnames: list[str],
                      out_ttf: pathlib.Path, subfamily: str, ps_name: str, weight: int,
                      moat_r: float, moat_k: float, outer_r: float, outer_gain: float,
                      pad_u: int, is_italic: bool = False):
    font = TTFont(src_ttf)
    for tbl in ("cvt ", "fpgm", "prep"):
        if tbl in font:
            del font[tbl]
    set_names(font, FAMILY, subfamily, ps_name, weight, is_italic=is_italic)

    upm = font["head"].unitsPerEm
    glyph_order = font.getGlyphOrder()
    glyf_tbl = font["glyf"]
    hmtx_tbl = font["hmtx"]
    target_set = set(target_gnames) & set(glyph_order)

    expanded_min = {}
    for gn in target_set:
        expanded_min[gn] = expand_glyf_bbox(font, glyf_tbl, hmtx_tbl, gn, pad_u)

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
                res = make_la_glow_png(px, cw, ch, ox, oy, ppem, moat_r, moat_k, outer_r, outer_gain)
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
    font.save(out_ttf)
    print(f"Saved glow   {out_ttf.name:28s} (usWeight={weight:3d}, {out_ttf.stat().st_size / 1024:6.1f} KB)")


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


def align_contour(c_reg, c_bld):
    pts_r, fl_r = c_reg
    pts_b, fl_b = c_bld
    n = len(pts_r)
    assert len(pts_b) == n
    best_dist = float("inf")
    best_rot = None
    for shift in range(n):
        rb_fl = fl_b[shift:] + fl_b[:shift]
        if rb_fl != fl_r:
            continue
        rb_pts = pts_b[shift:] + pts_b[:shift]
        dist = sum((ax - bx) ** 2 + (ay - by) ** 2 for (ax, ay), (bx, by) in zip(pts_r, rb_pts))
        if dist < best_dist:
            best_dist = dist
            best_rot = (rb_pts, rb_fl)
    assert best_rot is not None
    return best_rot


def expand_implicit_oncurves(pts, fl):
    out_p, out_f = [], []
    n = len(pts)
    for i in range(n):
        out_p.append(pts[i])
        out_f.append(fl[i])
        nxt = (i + 1) % n
        if fl[i] == 0 and fl[nxt] == 0:
            out_p.append(((pts[i][0] + pts[nxt][0]) / 2.0, (pts[i][1] + pts[nxt][1]) / 2.0))
            out_f.append(1)
    return out_p, out_f


def subdivide_quad_run(pts, fl):
    ep, ef = expand_implicit_oncurves(pts, fl)
    out_p, out_f = [], []
    n = len(ep)
    i = 0
    while i < n:
        if ef[i] == 1 and ef[(i + 1) % n] == 0 and ef[(i + 2) % n] == 1:
            p0, p1, p2 = ep[i], ep[(i + 1) % n], ep[(i + 2) % n]
            q0 = ((p0[0] + p1[0]) / 2.0, (p0[1] + p1[1]) / 2.0)
            q1 = ((p1[0] + p2[0]) / 2.0, (p1[1] + p2[1]) / 2.0)
            mid = ((q0[0] + q1[0]) / 2.0, (q0[1] + q1[1]) / 2.0)
            out_p.extend([p0, q0, mid, q1])
            out_f.extend([1, 0, 1, 0])
            i += 2
        else:
            out_p.append(ep[i])
            out_f.append(ef[i])
            i += 1
    return out_p, out_f


def interpolate_glyph(fr, fb, ch, t):
    gr, gb = fr["glyf"][ch], fb["glyf"][ch]
    cr, cb = split_contours(gr), split_contours(gb)
    assert len(cr) == len(cb)
    out_contours = []
    for (pr, fr_), (pb, fb_) in zip(cr, cb):
        if len(pr) != len(pb):
            epr, efr = expand_implicit_oncurves(pr, fr_)
            epb, efb = expand_implicit_oncurves(pb, fb_)
            if len(epr) == len(epb):
                pr, fr_, pb, fb_ = epr, efr, epb, efb
            else:
                spb, sfb = subdivide_quad_run(pb, fb_)
                assert len(epr) == len(spb)
                pr, fr_, pb, fb_ = epr, efr, spb, sfb
        pb_al, _ = align_contour((pr, fr_), (pb, fb_))
        max_d = max(math.hypot(ax - bx, ay - by) for (ax, ay), (bx, by) in zip(pr, pb_al))
        assert max_d < 350, f"Unexpected alignment delta on {ch}: {max_d:.1f}"
        interp_pts = [(ax + (bx - ax) * t, ay + (by - ay) * t) for (ax, ay), (bx, by) in zip(pr, pb_al)]
        out_contours.append((interp_pts, fr_))
    return join_contours(gr, out_contours)


def build_vector_weight(src_ttf: pathlib.Path, out_ttf: pathlib.Path,
                        subfamily: str, ps_name: str, weight: int, is_italic: bool = False):
    font = TTFont(src_ttf)
    set_names(font, FAMILY, subfamily, ps_name, weight, is_italic=is_italic)
    font.save(out_ttf)
    print(f"Saved vector {out_ttf.name:28s} (usWeight={weight:3d}, {out_ttf.stat().st_size / 1024:6.1f} KB)")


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
    print(f"Saved calt   {out_ttf.name:28s} (usWeight={weight:3d}, {out_ttf.stat().st_size / 1024:6.1f} KB, {len(SQL_KEYWORDS)} SQL kws / GSUB {gsub_kb:.1f} KB)")


def main():
    if len(sys.argv) != 3:
        print("Usage: build_meslo_glow.py <src_meslo_dir> <out_fonts_dir>")
        sys.exit(1)

    src_dir = pathlib.Path(sys.argv[1]).resolve()
    out_dir = pathlib.Path(sys.argv[2]).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    src_reg = src_dir / "MesloLGS-Regular.ttf"
    src_it = src_dir / "MesloLGS-Italic.ttf"
    src_bld = src_dir / "MesloLGS-Bold.ttf"
    src_bi = src_dir / "MesloLGS-BoldItalic.ttf"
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

        strikes_reg, gnames_reg = load_raster_blob(blob_reg, TTFont(src_reg))
        strikes_it, gnames_it = load_raster_blob(blob_it, TTFont(src_it))

        build_vector_weight(src_reg, out_dir / "MesloGlow-Regular.ttf",    "Regular",     "MesloGlow-Regular",    400, False)
        build_vector_weight(src_it,  out_dir / "MesloGlow-Italic.ttf",     "Italic",      "MesloGlow-Italic",     400, True)
        build_vector_weight(src_bld, out_dir / "MesloGlow-Bold.ttf",       "Bold",        "MesloGlow-Bold",       700, False)
        build_vector_weight(src_bi,  out_dir / "MesloGlow-BoldItalic.ttf", "Bold Italic", "MesloGlow-BoldItalic", 700, True)

        build_sql_keyword_string_weight(
            src_reg, src_bld, out_dir / "MesloGlow-SQL.ttf",
            "SQL", "MesloGlow-SQL", 455,
        )

        build_sbix_weight(
            src_reg, strikes_reg, gnames_reg, out_dir / "MesloGlow-Shimmer.ttf",
            "Shimmer", "MesloGlow-Shimmer", 460,
            moat_r=0.060, moat_k=1.80, outer_r=0.240, outer_gain=0.360, pad_u=1650, is_italic=False,
        )
        build_sbix_weight(
            src_it, strikes_it, gnames_it, out_dir / "MesloGlow-ShimmerItalic.ttf",
            "Shimmer Italic", "MesloGlow-ShimmerItalic", 460,
            moat_r=0.060, moat_k=1.80, outer_r=0.240, outer_gain=0.360, pad_u=1650, is_italic=True,
        )
        build_sbix_weight(
            src_reg, strikes_reg, gnames_reg, out_dir / "MesloGlow-Subtle.ttf",
            "Subtle", "MesloGlow-Subtle", 465,
            moat_r=0.075, moat_k=2.80, outer_r=0.380, outer_gain=0.760, pad_u=2600, is_italic=False,
        )
        build_sbix_weight(
            src_it, strikes_it, gnames_it, out_dir / "MesloGlow-SubtleItalic.ttf",
            "Subtle Italic", "MesloGlow-SubtleItalic", 465,
            moat_r=0.075, moat_k=2.80, outer_r=0.380, outer_gain=0.760, pad_u=2600, is_italic=True,
        )
        build_sbix_weight(
            src_reg, strikes_reg, gnames_reg, out_dir / "MesloGlow-Balanced.ttf",
            "Balanced", "MesloGlow-Balanced", 470,
            moat_r=0.080, moat_k=2.95, outer_r=0.420, outer_gain=0.950, pad_u=2800, is_italic=False,
        )
        build_sbix_weight(
            src_reg, strikes_reg, gnames_reg, out_dir / "MesloGlow-Strong.ttf",
            "Strong", "MesloGlow-Strong", 475,
            moat_r=0.085, moat_k=2.50, outer_r=0.460, outer_gain=1.150, pad_u=3000, is_italic=False,
        )
        build_sbix_weight(
            src_reg, strikes_reg, gnames_reg, out_dir / "MesloGlow-Widest.ttf",
            "Widest", "MesloGlow-Widest", 490,
            moat_r=0.070, moat_k=1.95, outer_r=0.500, outer_gain=1.650, pad_u=3600, is_italic=False,
        )

    total = sum(p.stat().st_size for p in out_dir.glob("MesloGlow-*.ttf"))
    print(f"\nTotal across 12 faces: {total / (1024 * 1024):.2f} MB")


if __name__ == "__main__":
    main()
