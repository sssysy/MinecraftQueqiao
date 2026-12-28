"""「我的披风」卡片 PIL 渲染（复刻原版像素风样式）。"""

import math
from io import BytesIO
from typing import Protocol
from pathlib import Path
from collections.abc import Sequence

from PIL import Image, ImageDraw, ImageFont, UnidentifiedImageError

_RENDER_DIR = Path(__file__).parent
_FONT_PATH = _RENDER_DIR.parent / "fonts" / "mc-unicode-font.otf"
_TEXTURE2D_DIR = _RENDER_DIR / "texture2d"
_NO_CAPES_PNG = _TEXTURE2D_DIR / "no_capes.png"
_DEFAULT_AVATAR_PNG = _TEXTURE2D_DIR / "default_head.png"
_MCLOGO_PNG = _TEXTURE2D_DIR / "mclogo.png"

_SCALE = 2
_CARD_W = 560 * _SCALE
_BORDER = 2 * _SCALE

_BG_CARD = (20, 20, 20)
_BG_BAR = (13, 13, 13)
_BG_FOOTER = (16, 16, 16)
_BORDER_CARD = (44, 44, 44)
_GREEN_LINE = (60, 133, 39)
_BORDER_FOOTER = (42, 42, 42)
_C_WHITE = (255, 255, 255)
_C_GRAY = (176, 176, 176)
_C_EN = (136, 136, 136)
_C_FOOTER = (119, 119, 119)
_C_ACTIVE_CN = (143, 212, 122)
_C_ACTIVE_EN = (106, 170, 92)
_C_NONE_TEXT = (176, 176, 176)

_FS_NAME = 22 * _SCALE
_FS_SUB = 12 * _SCALE
_FS_NONE = 18 * _SCALE
_FS_CN = 13 * _SCALE
_FS_EN = 10 * _SCALE
_FS_FOOTER = 10 * _SCALE

_NAME_LS = 1 * _SCALE
_NAME_MAX_W = 160 * _SCALE
_BOLD_STROKE = 1.5

_PROF_PAD_X = 18 * _SCALE
_PROF_PAD_Y = 16 * _SCALE
_AVATAR = 64 * _SCALE
_GAP_PROFILE = 12 * _SCALE
_LOGO_H = 28 * _SCALE
_GREEN_H = 3 * _SCALE
_WRAP_PAD_T = 18 * _SCALE
_WRAP_PAD_X = 14 * _SCALE
_WRAP_PAD_B = 8 * _SCALE
_GRID_GAP_R = 18 * _SCALE
_GRID_GAP_C = 10 * _SCALE
_CAPE_W = 80 * _SCALE
_CAPE_H = 128 * _SCALE
_CN_MT = 8 * _SCALE
_EN_MT = 3 * _SCALE
_FOOTER_MT = 10 * _SCALE
_FOOTER_BORDER = 2 * _SCALE
_FOOTER_PAD_Y = 10 * _SCALE
_FOOTER_PAD_X = 12 * _SCALE

_font_cache: dict[int, ImageFont.FreeTypeFont] = {}


class CapeRenderItem(Protocol):
    alias: str
    display_name: str
    is_active: bool
    image: bytes | None


def _font(size: int) -> ImageFont.FreeTypeFont:
    if size not in _font_cache:
        _font_cache[size] = ImageFont.truetype(str(_FONT_PATH), size=size)
    return _font_cache[size]


def _tw(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont) -> int:
    if not text:
        return 0
    box = draw.textbbox((0, 0), text, font=font)
    return int(box[2] - box[0])


def _th(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont) -> int:
    if not text:
        return 0
    box = draw.textbbox((0, 0), text, font=font)
    return int(box[3] - box[1])


def _draw_text(
    draw: ImageDraw.ImageDraw,
    xy: tuple[int, int],
    text: str,
    font: ImageFont.FreeTypeFont,
    fill: tuple[int, int, int],
    *,
    ls: int = 0,
    bold: bool = False,
) -> int:
    x, y = xy
    stroke = _BOLD_STROKE if bold else 0
    stroke_fill = fill if bold else None
    if ls == 0:
        draw.text(
            (x, y),
            text,
            font=font,
            fill=fill,
            stroke_width=stroke,
            stroke_fill=stroke_fill,
        )
        return _tw(draw, text, font)
    cx = x
    for ch in text:
        draw.text(
            (cx, y),
            ch,
            font=font,
            fill=fill,
            stroke_width=stroke,
            stroke_fill=stroke_fill,
        )
        cx += _tw(draw, ch, font) + ls
    return cx - x - (ls if text else 0)


def _wrap_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont,
    max_w: int,
) -> list[str]:
    if not text:
        return []
    lines: list[str] = []
    current = ""
    for ch in text:
        trial = current + ch
        if _tw(draw, trial, font) <= max_w:
            current = trial
            continue
        if not current:
            lines.append(ch)
            continue
        if " " in current:
            idx = current.rfind(" ")
            lines.append(current[:idx])
            current = current[idx + 1 :] + ch
        else:
            lines.append(current)
            current = ch
    if current:
        lines.append(current)
    return lines


def _process_cape_image(img_bytes: bytes) -> Image.Image:
    """提取披风背面图案并标准化为 80x128 像素风。"""
    with Image.open(BytesIO(img_bytes)) as opened:
        im = opened.convert("RGBA")
    w, h = im.size
    if w > h:
        scale = w / 64.0
        cropped = im.crop(
            (
                int(round(1 * scale)),
                int(round(1 * scale)),
                int(round(11 * scale)),
                int(round(17 * scale)),
            )
        )
        return cropped.resize((_CAPE_W, _CAPE_H), Image.Resampling.NEAREST)
    return im.resize((_CAPE_W, _CAPE_H), Image.Resampling.NEAREST)


def _load_rgba(path: Path) -> Image.Image:
    with Image.open(path) as opened:
        return opened.convert("RGBA")


def draw_my_capes_pil(
    player_name: str,
    capes: Sequence[CapeRenderItem],
    avatar_bytes: bytes | None = None,
) -> bytes:
    """绘制「我的披风」卡片，返回 PNG 字节。

    披风数 < 3 时整行居中；否则 3 列网格左对齐。
    """
    measure = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    f_name = _font(_FS_NAME)
    f_sub = _font(_FS_SUB)
    f_none = _font(_FS_NONE)
    f_cn = _font(_FS_CN)
    f_en = _font(_FS_EN)
    f_footer = _font(_FS_FOOTER)

    display_name = (player_name or "Steve").strip() or "Steve"
    name_lines = _wrap_text(measure, display_name, f_name, 300 * _SCALE)
    name_line_h = int(_FS_NAME * 1.2)
    profile_h = _PROF_PAD_Y * 2 + max(
        _AVATAR,
        name_line_h * len(name_lines) + int(_FS_SUB * 1.2) + 4 * _SCALE,
    )

    has_active = any(item.is_active for item in capes)
    items: list[tuple[str, str, str, bool, Image.Image | None]] = [("none", "无", "None", not has_active, None)]
    for cape in capes:
        raw_display = cape.display_name.strip()
        raw_alias = cape.alias.strip()
        if raw_display and raw_display != raw_alias:
            cn, en = raw_display, raw_alias
        else:
            cn, en = (raw_alias or raw_display or "披风"), ""
        img: Image.Image | None = None
        if cape.image is not None:
            try:
                img = _process_cape_image(cape.image)
            except (UnidentifiedImageError, OSError, ValueError):
                img = None
        items.append(("cape", cn, en, cape.is_active, img))

    center_row = len(capes) < 3

    content_w = _CARD_W - _BORDER * 2
    grid_w = content_w - _WRAP_PAD_X * 2
    col_w = (grid_w - _GRID_GAP_C * 2) // 3

    item_heights: list[int] = []
    name_layouts: list[tuple[list[str], list[str]]] = []
    for _kind, cn, en, _active, _img in items:
        cn_lines = _wrap_text(measure, cn, f_cn, _NAME_MAX_W)
        en_lines = _wrap_text(measure, en, f_en, _NAME_MAX_W) if en else []
        name_layouts.append((cn_lines, en_lines))
        h = _CAPE_H
        if cn_lines:
            h += _CN_MT + int(_FS_CN * 1.25) * len(cn_lines)
        if en_lines:
            h += _EN_MT + int(_FS_EN * 1.2) * len(en_lines)
        item_heights.append(h)

    rows = max(1, math.ceil(len(items) / 3))
    row_heights = [max(item_heights[r * 3 : r * 3 + 3]) for r in range(rows)]
    grid_h = sum(row_heights) + _GRID_GAP_R * (rows - 1)
    wrap_h = _WRAP_PAD_T + grid_h + _WRAP_PAD_B

    footer_text = "Create by GsCore & Power by MinecraftQueqiao & Auther by sssysy"
    footer_lines = _wrap_text(measure, footer_text, f_footer, content_w - _FOOTER_PAD_X * 2)
    footer_h = _FOOTER_BORDER + _FOOTER_PAD_Y * 2 + int(_FS_FOOTER * 1.2) * max(1, len(footer_lines))

    card_h = _BORDER * 2 + profile_h + _GREEN_H + wrap_h + _FOOTER_MT + footer_h

    canvas = Image.new("RGBA", (_CARD_W, int(card_h)), _BG_CARD + (255,))
    draw = ImageDraw.Draw(canvas)
    draw.rectangle([0, 0, _CARD_W - 1, card_h - 1], outline=_BORDER_CARD + (255,), width=_BORDER)

    bar_y = _BORDER
    draw.rectangle(
        [_BORDER, bar_y, _CARD_W - _BORDER - 1, bar_y + profile_h - 1],
        fill=_BG_BAR + (255,),
    )
    draw.rectangle(
        [_BORDER, bar_y + profile_h, _CARD_W - _BORDER - 1, bar_y + profile_h + _GREEN_H - 1],
        fill=_GREEN_LINE + (255,),
    )

    ax = _BORDER + _PROF_PAD_X
    ay = bar_y + (profile_h - _AVATAR) // 2
    av: Image.Image
    if avatar_bytes is not None:
        try:
            with Image.open(BytesIO(avatar_bytes)) as opened:
                av = opened.convert("RGBA")
        except (UnidentifiedImageError, OSError, ValueError):
            av = _load_rgba(_DEFAULT_AVATAR_PNG)
    else:
        av = _load_rgba(_DEFAULT_AVATAR_PNG)
    av = av.resize((_AVATAR, _AVATAR), Image.Resampling.NEAREST)
    canvas.paste(av, (ax, ay), av.split()[3])

    tx = ax + _AVATAR + _GAP_PROFILE
    total_name_h = name_line_h * len(name_lines) + int(_FS_SUB * 1.2) + 4 * _SCALE
    ty = bar_y + (profile_h - total_name_h) // 2
    for i, line in enumerate(name_lines):
        _draw_text(
            draw,
            (tx, ty + i * name_line_h),
            line,
            f_name,
            _C_WHITE,
            ls=_NAME_LS,
            bold=True,
        )
    draw.text(
        (tx, ty + name_line_h * len(name_lines) + 4 * _SCALE),
        "已拥有披风",
        font=f_sub,
        fill=_C_GRAY,
    )

    logo = _load_rgba(_MCLOGO_PNG)
    logo_w = int(_LOGO_H * logo.width / logo.height)
    logo = logo.resize((logo_w, _LOGO_H), Image.Resampling.LANCZOS)
    canvas.paste(
        logo,
        (_CARD_W - _BORDER - _PROF_PAD_X - logo_w, bar_y + (profile_h - _LOGO_H) // 2),
        logo.split()[3],
    )

    grid_top = _BORDER + profile_h + _GREEN_H + _WRAP_PAD_T
    for idx, (kind, _cn, _en, active, img) in enumerate(items):
        r, c = divmod(idx, 3)
        row_top = grid_top + sum(row_heights[:r]) + _GRID_GAP_R * r
        if center_row:
            n = min(3, len(items))
            block_w = n * col_w + (n - 1) * _GRID_GAP_C
            origin_x = _BORDER + _WRAP_PAD_X + (grid_w - block_w) // 2
        else:
            origin_x = _BORDER + _WRAP_PAD_X
        col_left = origin_x + c * (col_w + _GRID_GAP_C)
        x0 = col_left + (col_w - _CAPE_W) // 2
        y0 = row_top

        if kind == "none":
            no_img = _load_rgba(_NO_CAPES_PNG).resize((_CAPE_W, _CAPE_H), Image.Resampling.NEAREST)
            canvas.paste(no_img, (x0, y0), no_img.split()[3])
            ftxt = "无"
            ls = 4 * _SCALE
            tws = _tw(draw, ftxt, f_none) + (len(ftxt) - 1) * ls
            ths = _th(draw, ftxt, f_none)
            _draw_text(
                draw,
                (x0 + (_CAPE_W - tws) // 2 + 2 * _SCALE, y0 + (_CAPE_H - ths) // 2),
                ftxt,
                f_none,
                _C_NONE_TEXT,
                ls=ls,
            )
        elif img is not None:
            canvas.paste(img, (x0, y0), img.split()[3])

        cn_lines, en_lines = name_layouts[idx]
        cn_color = _C_ACTIVE_CN if active else _C_WHITE
        en_color = _C_ACTIVE_EN if active else _C_EN
        name_y = y0 + _CAPE_H
        if cn_lines:
            name_y += _CN_MT
            lh = int(_FS_CN * 1.25)
            for i, line in enumerate(cn_lines):
                lw = _tw(draw, line, f_cn)
                draw.text(
                    (col_left + (col_w - lw) // 2, name_y + i * lh),
                    line,
                    font=f_cn,
                    fill=cn_color,
                )
            name_y += lh * len(cn_lines)
        if en_lines:
            name_y += _EN_MT
            lh = int(_FS_EN * 1.2)
            for i, line in enumerate(en_lines):
                lw = _tw(draw, line, f_en)
                draw.text(
                    (col_left + (col_w - lw) // 2, name_y + i * lh),
                    line,
                    font=f_en,
                    fill=en_color,
                )

    fy = _BORDER + profile_h + _GREEN_H + wrap_h + _FOOTER_MT
    draw.rectangle(
        [_BORDER, fy, _CARD_W - _BORDER - 1, fy + _FOOTER_BORDER - 1],
        fill=_BORDER_FOOTER + (255,),
    )
    draw.rectangle(
        [_BORDER, fy + _FOOTER_BORDER, _CARD_W - _BORDER - 1, card_h - _BORDER - 1],
        fill=_BG_FOOTER + (255,),
    )
    text_y = fy + _FOOTER_BORDER + _FOOTER_PAD_Y
    parts = [
        ("Create by ", _C_FOOTER),
        ("GsCore", _C_WHITE),
        (" & Power by ", _C_FOOTER),
        ("MinecraftQueqiao", _C_WHITE),
        (" & Auther by ", _C_FOOTER),
        ("sssysy", _C_WHITE),
    ]
    line_w = sum(_tw(draw, text, f_footer) for text, _color in parts)
    cx = (_CARD_W - line_w) // 2
    for text, color in parts:
        draw.text((cx, text_y), text, font=f_footer, fill=color)
        cx += _tw(draw, text, f_footer)

    buf = BytesIO()
    canvas.save(buf, format="PNG")
    return buf.getvalue()
