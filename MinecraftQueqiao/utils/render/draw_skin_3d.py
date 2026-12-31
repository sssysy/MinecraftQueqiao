"""纯 Pillow 正面斜 45° Minecraft 皮肤立体渲染（支持双层外层与披风）。"""

import math
from io import BytesIO
from typing import TypeAlias
from dataclasses import dataclass

from PIL import Image, ImageDraw

from gsuid_core.logger import logger

Vec3: TypeAlias = tuple[float, float, float]
Vec2: TypeAlias = tuple[float, float]
UvBox: TypeAlias = tuple[int, int, int, int]


@dataclass(frozen=True)
class _FaceDef:
    name: str
    uv: UvBox
    tl: Vec3
    tr: Vec3
    bl: Vec3
    br: Vec3
    normal: Vec3
    shade: float


@dataclass(frozen=True)
class _PartDef:
    depth: float
    texture: Image.Image
    inner_faces: list[_FaceDef]
    outer_faces: list[_FaceDef] | None
    mirror_faces: bool = False


def _rot_y(p: Vec3, rad: float) -> Vec3:
    x, y, z = p
    c, s = math.cos(rad), math.sin(rad)
    return (x * c + z * s, y, -x * s + z * c)


def _rot_x(p: Vec3, rad: float) -> Vec3:
    x, y, z = p
    c, s = math.cos(rad), math.sin(rad)
    return (x, y * c - z * s, y * s + z * c)


def _transform_point(p: Vec3, yaw: float, pitch: float) -> Vec3:
    return _rot_x(_rot_y(p, yaw), pitch)


def _shade_image(img: Image.Image, factor: float) -> Image.Image:
    if factor >= 0.999:
        return img
    r, g, b, a = img.split()
    lut = [min(255, int(round(i * factor))) for i in range(256)]
    return Image.merge("RGBA", (r.point(lut), g.point(lut), b.point(lut), a))


def _solve_affine_inverse(
    dst_tl: Vec2,
    dst_tr: Vec2,
    dst_bl: Vec2,
    src_w: float,
    src_h: float,
) -> tuple[float, float, float, float, float, float] | None:
    """求将屏幕像素 (x, y) 反映射到源纹理 (u, v) 的仿射系数。"""
    ux = (dst_tr[0] - dst_tl[0]) / src_w
    uy = (dst_tr[1] - dst_tl[1]) / src_w
    vx = (dst_bl[0] - dst_tl[0]) / src_h
    vy = (dst_bl[1] - dst_tl[1]) / src_h
    det = ux * vy - uy * vx
    if abs(det) < 1e-8:
        return None
    inv_det = 1.0 / det
    a = vy * inv_det
    b = -vx * inv_det
    d = -uy * inv_det
    e = ux * inv_det
    tx, ty = dst_tl
    c = -(a * tx + b * ty)
    f = -(d * tx + e * ty)
    return (a, b, c, d, e, f)


def _box_faces(
    cx: float,
    cy: float,
    cz: float,
    w: float,
    h: float,
    d: float,
    uv_ox: int,
    uv_oy: int,
    uv_w: int,
    uv_h: int,
    uv_d: int,
    *,
    inflate: float = 0.0,
    tilt_x: float = 0.0,
    pivot: Vec3 | None = None,
) -> list[_FaceDef]:
    hx = w / 2.0 + inflate
    hy = h / 2.0 + inflate
    hz = d / 2.0 + inflate

    def place(lx: float, ly: float, lz: float) -> Vec3:
        x, y, z = cx + lx, cy + ly, cz + lz
        if tilt_x != 0.0 and pivot is not None:
            px, py, pz = pivot
            rx, ry, rz = _rot_x((x - px, y - py, z - pz), tilt_x)
            return (px + rx, py + ry, pz + rz)
        return (x, y, z)

    def place_n(nx: float, ny: float, nz: float) -> Vec3:
        if tilt_x != 0.0:
            return _rot_x((nx, ny, nz), tilt_x)
        return (nx, ny, nz)

    return [
        _FaceDef(
            name="top",
            uv=(uv_ox + uv_d, uv_oy, uv_ox + uv_d + uv_w, uv_oy + uv_d),
            tl=place(-hx, hy, -hz),
            tr=place(hx, hy, -hz),
            bl=place(-hx, hy, hz),
            br=place(hx, hy, hz),
            normal=place_n(0.0, 1.0, 0.0),
            shade=1.00,
        ),
        _FaceDef(
            name="bottom",
            uv=(uv_ox + uv_d + uv_w, uv_oy, uv_ox + uv_d + uv_w * 2, uv_oy + uv_d),
            tl=place(-hx, -hy, hz),
            tr=place(hx, -hy, hz),
            bl=place(-hx, -hy, -hz),
            br=place(hx, -hy, -hz),
            normal=place_n(0.0, -1.0, 0.0),
            shade=0.62,
        ),
        _FaceDef(
            name="right",
            uv=(uv_ox, uv_oy + uv_d, uv_ox + uv_d, uv_oy + uv_d + uv_h),
            tl=place(-hx, hy, -hz),
            tr=place(-hx, hy, hz),
            bl=place(-hx, -hy, -hz),
            br=place(-hx, -hy, hz),
            normal=place_n(-1.0, 0.0, 0.0),
            shade=0.78,
        ),
        _FaceDef(
            name="front",
            uv=(uv_ox + uv_d, uv_oy + uv_d, uv_ox + uv_d + uv_w, uv_oy + uv_d + uv_h),
            tl=place(-hx, hy, hz),
            tr=place(hx, hy, hz),
            bl=place(-hx, -hy, hz),
            br=place(hx, -hy, hz),
            normal=place_n(0.0, 0.0, 1.0),
            shade=0.96,
        ),
        _FaceDef(
            name="left",
            uv=(uv_ox + uv_d + uv_w, uv_oy + uv_d, uv_ox + uv_d * 2 + uv_w, uv_oy + uv_d + uv_h),
            tl=place(hx, hy, hz),
            tr=place(hx, hy, -hz),
            bl=place(hx, -hy, hz),
            br=place(hx, -hy, -hz),
            normal=place_n(1.0, 0.0, 0.0),
            shade=0.78,
        ),
        _FaceDef(
            name="back",
            uv=(uv_ox + uv_d * 2 + uv_w, uv_oy + uv_d, uv_ox + uv_d * 2 + uv_w * 2, uv_oy + uv_d + uv_h),
            tl=place(hx, hy, -hz),
            tr=place(-hx, hy, -hz),
            bl=place(hx, -hy, -hz),
            br=place(-hx, -hy, -hz),
            normal=place_n(0.0, 0.0, -1.0),
            shade=0.70,
        ),
    ]


def _mirror_face_uvs(faces: list[_FaceDef]) -> list[_FaceDef]:
    """64x32 旧版皮肤镜像复用右侧四肢时互换左右侧面 UV。"""
    right_uv: UvBox | None = None
    left_uv: UvBox | None = None
    for f in faces:
        if f.name == "right":
            right_uv = f.uv
        elif f.name == "left":
            left_uv = f.uv
    if right_uv is None or left_uv is None:
        return faces
    remapped: list[_FaceDef] = []
    for f in faces:
        uv = f.uv
        if f.name == "right":
            uv = left_uv
        elif f.name == "left":
            uv = right_uv
        remapped.append(
            _FaceDef(
                name=f.name,
                uv=uv,
                tl=f.tl,
                tr=f.tr,
                bl=f.bl,
                br=f.br,
                normal=f.normal,
                shade=f.shade,
            )
        )
    return remapped


def _paste_face(
    canvas: Image.Image,
    tex: Image.Image,
    face: _FaceDef,
    shade: float,
    yaw: float,
    pitch: float,
    scale: float,
    origin_x: float,
    origin_y: float,
) -> None:
    if tex.getbbox() is None:
        return

    def proj(p: Vec3) -> Vec2:
        rx, ry, _rz = _transform_point(p, yaw, pitch)
        return (origin_x + rx * scale, origin_y - ry * scale)

    p_tl = proj(face.tl)
    p_tr = proj(face.tr)
    p_bl = proj(face.bl)
    p_br = proj(face.br)

    # 轻微外扩防止超采样斜边相邻面出现 1px 接缝
    mx = (p_tl[0] + p_tr[0] + p_bl[0] + p_br[0]) * 0.25
    my = (p_tl[1] + p_tr[1] + p_bl[1] + p_br[1]) * 0.25

    def expand(p: Vec2) -> Vec2:
        dx, dy = p[0] - mx, p[1] - my
        dist = math.hypot(dx, dy)
        if dist < 1e-6:
            return p
        return (p[0] + dx / dist * 0.35, p[1] + dy / dist * 0.35)

    e_tl, e_tr, e_bl, e_br = expand(p_tl), expand(p_tr), expand(p_bl), expand(p_br)
    min_x = max(0, int(math.floor(min(e_tl[0], e_tr[0], e_bl[0], e_br[0]))))
    max_x = min(canvas.width, int(math.ceil(max(e_tl[0], e_tr[0], e_bl[0], e_br[0]))) + 1)
    min_y = max(0, int(math.floor(min(e_tl[1], e_tr[1], e_bl[1], e_br[1]))))
    max_y = min(canvas.height, int(math.ceil(max(e_tl[1], e_tr[1], e_bl[1], e_br[1]))) + 1)
    if max_x <= min_x or max_y <= min_y:
        return

    l_tl = (p_tl[0] - min_x, p_tl[1] - min_y)
    l_tr = (p_tr[0] - min_x, p_tr[1] - min_y)
    l_bl = (p_bl[0] - min_x, p_bl[1] - min_y)
    coeffs = _solve_affine_inverse(l_tl, l_tr, l_bl, float(tex.width), float(tex.height))
    if coeffs is None:
        return

    shaded = _shade_image(tex, shade)
    warped = shaded.transform(
        (max_x - min_x, max_y - min_y),
        Image.Transform.AFFINE,
        coeffs,
        resample=Image.Resampling.NEAREST,
    )
    mask = Image.new("L", warped.size, 0)
    mdraw = ImageDraw.Draw(mask)
    poly = [
        (e_tl[0] - min_x, e_tl[1] - min_y),
        (e_tr[0] - min_x, e_tr[1] - min_y),
        (e_br[0] - min_x, e_br[1] - min_y),
        (e_bl[0] - min_x, e_bl[1] - min_y),
    ]
    mdraw.polygon(poly, fill=255)
    warped_alpha = Image.composite(warped.split()[3], Image.new("L", warped.size, 0), mask)
    warped.putalpha(warped_alpha)
    canvas.alpha_composite(warped, (min_x, min_y))


def render_skin_3d(
    skin_bytes: bytes,
    *,
    variant: str = "classic",
    cape_bytes: bytes | None = None,
    width: int = 420,
    height: int = 640,
    yaw_deg: float = 45.0,
    pitch_deg: float = 14.0,
) -> Image.Image:
    """渲染正面斜 45° 自然站直立体皮肤（含双层外层与可选披风），返回 RGBA Image。"""
    ss = 2
    cw, ch = width * ss, height * ss
    canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))

    with Image.open(BytesIO(skin_bytes)) as opened:
        skin = opened.convert("RGBA")
    if skin.width < 64 or skin.height < 32:
        raise ValueError(f"皮肤尺寸无效: {skin.size[0]}x{skin.size[1]}")

    legacy = skin.height < 64
    arm_w = 3 if variant == "slim" else 4
    yaw = math.radians(yaw_deg)
    pitch = math.radians(pitch_deg)

    bounds: list[Vec3] = [
        (-8.25, 0.0, -4.5),
        (8.25, 0.0, -4.5),
        (-8.25, 32.5, 4.5),
        (8.25, 32.5, 4.5),
        (-8.25, 0.0, 4.5),
        (8.25, 32.5, -4.5),
        (-4.5, 32.5, 4.5),
        (4.5, 32.5, -4.5),
    ]
    xs = [_transform_point(p, yaw, pitch)[0] for p in bounds]
    ys = [_transform_point(p, yaw, pitch)[1] for p in bounds]
    span_x = max(xs) - min(xs)
    span_y = max(ys) - min(ys)
    scale = min((cw * 0.88) / span_x, (ch * 0.90) / span_y)
    mid_x = (min(xs) + max(xs)) * 0.5
    mid_y = (min(ys) + max(ys)) * 0.5
    origin_x = cw * 0.5 - mid_x * scale
    origin_y = ch * 0.5 + mid_y * scale

    parts: list[_PartDef] = []

    def add_part(
        center: Vec3,
        size: tuple[float, float, float],
        base_uv: tuple[int, int],
        outer_uv: tuple[int, int] | None,
        inflate: float,
        *,
        mirror_faces: bool = False,
    ) -> None:
        w, h, d = size
        uv_w, uv_h, uv_d = int(w), int(h), int(d)
        cx, cy, cz = center
        inner = _box_faces(cx, cy, cz, w, h, d, base_uv[0], base_uv[1], uv_w, uv_h, uv_d)
        if mirror_faces:
            inner = _mirror_face_uvs(inner)
        outer: list[_FaceDef] | None = None
        if outer_uv is not None:
            outer = _box_faces(
                cx,
                cy,
                cz,
                w,
                h,
                d,
                outer_uv[0],
                outer_uv[1],
                uv_w,
                uv_h,
                uv_d,
                inflate=inflate,
            )
            if mirror_faces:
                outer = _mirror_face_uvs(outer)
        depth = _transform_point(center, yaw, pitch)[2]
        parts.append(
            _PartDef(
                depth=depth,
                texture=skin,
                inner_faces=inner,
                outer_faces=outer,
                mirror_faces=mirror_faces,
            )
        )

    add_part(
        (2.0, 6.0, 0.0),
        (4.0, 12.0, 4.0),
        (0, 16) if legacy else (16, 48),
        None if legacy else (0, 48),
        0.25,
        mirror_faces=legacy,
    )
    add_part(
        (-2.0, 6.0, 0.0),
        (4.0, 12.0, 4.0),
        (0, 16),
        None if legacy else (0, 32),
        0.25,
    )
    add_part(
        (0.0, 18.0, 0.0),
        (8.0, 12.0, 4.0),
        (16, 16),
        None if legacy else (16, 32),
        0.25,
    )
    add_part(
        (4.0 + arm_w / 2.0, 18.0, 0.0),
        (float(arm_w), 12.0, 4.0),
        (40, 16) if legacy else (32, 48),
        None if legacy else (48, 48),
        0.25,
        mirror_faces=legacy,
    )
    add_part(
        (-4.0 - arm_w / 2.0, 18.0, 0.0),
        (float(arm_w), 12.0, 4.0),
        (40, 16),
        None if legacy else (40, 32),
        0.25,
    )
    add_part((0.0, 28.0, 0.0), (8.0, 8.0, 8.0), (0, 0), (32, 0), 0.50)

    if cape_bytes is not None:
        cape_part = _build_cape_part(cape_bytes, yaw, pitch)
        if cape_part is not None:
            parts.append(cape_part)

    parts.sort(key=lambda item: item.depth)

    for part in parts:
        if part.outer_faces is not None:
            # 先画外层背面，保证透明镂空区域能透出内表面
            for face in part.outer_faces:
                if _transform_point(face.normal, yaw, pitch)[2] < -1e-4:
                    tex = part.texture.crop(face.uv)
                    if part.mirror_faces:
                        tex = tex.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
                    _paste_face(canvas, tex, face, face.shade * 0.9, yaw, pitch, scale, origin_x, origin_y)

        for face in part.inner_faces:
            if _transform_point(face.normal, yaw, pitch)[2] > 1e-4:
                tex = part.texture.crop(face.uv)
                if part.mirror_faces:
                    tex = tex.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
                _paste_face(canvas, tex, face, face.shade, yaw, pitch, scale, origin_x, origin_y)

        if part.outer_faces is not None:
            for face in part.outer_faces:
                if _transform_point(face.normal, yaw, pitch)[2] > 1e-4:
                    tex = part.texture.crop(face.uv)
                    if part.mirror_faces:
                        tex = tex.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
                    _paste_face(canvas, tex, face, face.shade, yaw, pitch, scale, origin_x, origin_y)

    return canvas.resize((width, height), Image.Resampling.LANCZOS)


def _build_cape_part(cape_bytes: bytes, yaw: float, pitch: float) -> _PartDef | None:
    try:
        with Image.open(BytesIO(cape_bytes)) as opened:
            cape_img = opened.convert("RGBA")
    except (OSError, ValueError) as exc:
        logger.warning(f"[鹊桥] 披风贴图解码失败，跳过立体披风叠加: {type(exc).__name__}")
        return None

    cape_scale = max(1, cape_img.width // 64)
    if cape_img.width != 64 * cape_scale or cape_img.height < 32 * cape_scale:
        cape_img = cape_img.resize((64, 32), Image.Resampling.NEAREST)
        cape_scale = 1

    cape_center: Vec3 = (0.0, 15.6, -2.55)
    cape_pivot: Vec3 = (0.0, 23.6, -2.05)
    raw_faces = _box_faces(
        cape_center[0],
        cape_center[1],
        cape_center[2],
        10.0,
        16.0,
        1.0,
        0,
        0,
        10 * cape_scale,
        16 * cape_scale,
        1 * cape_scale,
        tilt_x=math.radians(6.0),
        pivot=cape_pivot,
    )
    cape_faces: list[_FaceDef] = []
    for f in raw_faces:
        uv = f.uv
        if f.name == "back":
            uv = (1 * cape_scale, 1 * cape_scale, 11 * cape_scale, 17 * cape_scale)
        elif f.name == "front":
            uv = (12 * cape_scale, 1 * cape_scale, 22 * cape_scale, 17 * cape_scale)
        cape_faces.append(
            _FaceDef(
                name=f.name,
                uv=uv,
                tl=f.tl,
                tr=f.tr,
                bl=f.bl,
                br=f.br,
                normal=f.normal,
                shade=f.shade,
            )
        )
    cape_depth = _transform_point(cape_center, yaw, pitch)[2] - 0.5
    return _PartDef(depth=cape_depth, texture=cape_img, inner_faces=cape_faces, outer_faces=None)
