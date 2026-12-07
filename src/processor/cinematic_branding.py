"""Cinematic Wrestling Revolution thumbnail branding engine."""

import math
import random
from pathlib import Path
from typing import Optional, Tuple, List
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import numpy as np

# Palette of grunge splatter badge colors (matching the sample thumbnails)
BADGE_PALETTE = [
    (215, 25, 28),    # Crimson Red (Ep 1, 2)
    (230, 160, 20),   # Amber Yellow (Ep 3)
    (34, 155, 60),    # Emerald Green (Ep 4)
    (15, 115, 215),   # Cobalt Blue (Ep 5)
    (125, 35, 165),   # Royal Purple (Ep 6)
    (235, 85, 20),    # Flame Orange (Ep 7)
    (200, 20, 40),    # Blood Red (Ep 8)
    (0, 185, 220),    # Cyan Blue (Ep 9)
    (210, 25, 30),    # Deep Crimson (Ep 10)
    (25, 165, 80),    # Toxic Green (Ep 11)
]


def _get_badge_color(episode: int) -> Tuple[int, int, int]:
    return BADGE_PALETTE[(episode - 1) % len(BADGE_PALETTE)]


def _load_font(names: List[str], size: int) -> ImageFont.ImageFont:
    # 1. Project bundled fonts directory (guaranteed cross-platform reliability)
    bundled_dirs = [
        Path("config/fonts"),
        Path(__file__).resolve().parent.parent.parent / "config" / "fonts",
        Path("assets/fonts"),
        Path(__file__).resolve().parent.parent.parent / "assets" / "fonts",
    ]

    # Include Linux equivalents for high-impact bold typography
    extended_names = list(names)
    for linux_alt in [
        "DejaVuSans-Bold.ttf",
        "LiberationSans-Bold.ttf",
        "FreeSansBold.ttf",
        "DejaVuSans.ttf",
        "LiberationSans-Regular.ttf",
    ]:
        if linux_alt not in extended_names:
            extended_names.append(linux_alt)

    # Check bundled directories first
    for bdir in bundled_dirs:
        if bdir.exists():
            for name in extended_names:
                fpath = bdir / name
                if fpath.exists():
                    try:
                        return ImageFont.truetype(str(fpath), size)
                    except Exception:
                        pass

    # Check system font directories
    sys_font_dirs = [
        Path("C:/Windows/Fonts"),
        Path("/usr/share/fonts"),
        Path("/usr/local/share/fonts"),
        Path.home() / ".fonts",
    ]
    for sdir in sys_font_dirs:
        if sdir.exists():
            for name in extended_names:
                fpath = sdir / name
                if fpath.exists():
                    try:
                        return ImageFont.truetype(str(fpath), size)
                    except Exception:
                        pass
                # Recursive search in system subdirectories (e.g. /usr/share/fonts/truetype/...)
                try:
                    matches = list(sdir.rglob(name))
                    if matches:
                        return ImageFont.truetype(str(matches[0]), size)
                except Exception:
                    pass

    return ImageFont.load_default()



def draw_paint_splatter_badge(
    draw: ImageDraw.Draw,
    center: Tuple[int, int],
    badge_text: str,
    color: Tuple[int, int, int],
    badge_w: int = 240,
    badge_h: int = 150,
) -> None:
    """Draws an authentic, weathered paint-splatter grunge badge with white distressed text."""
    cx, cy = center
    rng = random.Random(abs(hash(badge_text)))

    # Main organic paint splatter blotch using cluster of jittered circles
    num_blotches = 28
    for _ in range(num_blotches):
        bx = cx + rng.randint(-int(badge_w * 0.35), int(badge_w * 0.35))
        by = cy + rng.randint(-int(badge_h * 0.32), int(badge_h * 0.32))
        rx = rng.randint(int(badge_w * 0.15), int(badge_w * 0.32))
        ry = rng.randint(int(badge_h * 0.18), int(badge_h * 0.38))
        draw.ellipse([bx - rx, by - ry, bx + rx, by + ry], fill=(*color, 245))

    # Extended radial splatter spikes and drips
    num_spikes = 32
    for _ in range(num_spikes):
        angle = rng.uniform(0, 2 * math.pi)
        dist = rng.uniform(badge_w * 0.32, badge_w * 0.65)
        sx = cx + int(math.cos(angle) * dist)
        sy = cy + int(math.sin(angle) * dist * (badge_h / badge_w * 1.2))
        dot_rad = rng.randint(3, 14)
        draw.ellipse([sx - dot_rad, sy - dot_rad, sx + dot_rad, sy + dot_rad], fill=(*color, 230))

    # Few splatter lines radiating outwards
    for _ in range(12):
        angle = rng.uniform(0, 2 * math.pi)
        start_d = rng.uniform(badge_w * 0.25, badge_w * 0.45)
        len_d = rng.uniform(20, 60)
        x1 = cx + int(math.cos(angle) * start_d)
        y1 = cy + int(math.sin(angle) * start_d)
        x2 = cx + int(math.cos(angle) * (start_d + len_d))
        y2 = cy + int(math.sin(angle) * (start_d + len_d))
        draw.line([x1, y1, x2, y2], fill=(*color, 220), width=rng.randint(3, 7))

    # Distressed white text with dark grunge drop shadow
    font_num = _load_font(["impact.ttf", "arialbd.ttf", "segoeuib.ttf"], int(badge_h * 0.85))
    tbox = draw.textbbox((0, 0), badge_text, font=font_num)
    tw, th = tbox[2] - tbox[0], tbox[3] - tbox[1]
    tx, ty = cx - tw // 2, cy - th // 2 - int(badge_h * 0.05)

    # Black distressed shadow
    for ox, oy in [(-3, -3), (3, -3), (-3, 3), (3, 3), (0, 4), (4, 0)]:
        draw.text((tx + ox, ty + oy), badge_text, font=font_num, fill=(0, 0, 0, 220))

    # Main bold white text
    draw.text((tx, ty), badge_text, font=font_num, fill=(255, 255, 255, 255))


def draw_complementary_hook_badge(
    draw: ImageDraw.Draw,
    badge_text: str,
    pos: Tuple[int, int] = (60, 545),
    text_color: Tuple[int, int, int] = (255, 235, 59),  # High-impact neon yellow
    bg_color: Tuple[int, int, int] = (15, 18, 24),     # Deep charcoal glass
    border_color: Tuple[int, int, int] = (255, 179, 0), # Amber gold
) -> None:
    """Renders a 2-3 word high-contrast badge optimized for Suggested Videos small sidebar scale."""
    if not badge_text:
        return

    words = badge_text.strip().split()
    clean_badge = " ".join(words[:3]).upper()

    x0, y0 = pos
    font_badge = _load_font(["impact.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"], 42)
    tbox = draw.textbbox((0, 0), clean_badge, font=font_badge)
    tw, th = tbox[2] - tbox[0], tbox[3] - tbox[1]

    pad_x, pad_y = 20, 12
    rect_w = tw + pad_x * 2
    if x0 + rect_w > 1252:
        x0 = max(28, 1252 - rect_w)
    rect = [x0, y0, x0 + rect_w, y0 + th + pad_y * 2]

    # Draw dark backing plate with vibrant gold border
    draw.rounded_rectangle(
        rect,
        radius=12,
        fill=(*bg_color, 240),
        outline=(*border_color, 255),
        width=4,
    )

    # Thick black stroke for ultra-high contrast against any background
    tx = x0 + pad_x
    ty = y0 + pad_y - int(th * 0.08)
    stroke_w = 4
    for dx in range(-stroke_w, stroke_w + 1):
        for dy in range(-stroke_w, stroke_w + 1):
            if dx * dx + dy * dy <= stroke_w * stroke_w:
                draw.text((tx + dx, ty + dy), clean_badge, font=font_badge, fill=(0, 0, 0, 255))

    # Foreground high-contrast vibrant text
    draw.text((tx, ty), clean_badge, font=font_badge, fill=(*text_color, 255))


def _draw_vector_fist_emblem(
    draw: ImageDraw.Draw,
    base_center: Tuple[int, int],
    scale: float = 1.0,
) -> None:
    """Draws a geometric stylized raised red fist emblem inspired by the arena apron aesthetic."""
    cx, cy = base_center
    # Forearm trapezoid (widening toward bottom apron edge, tilted slightly like the apron art)
    arm_poly = [
        (cx - int(18 * scale), cy - int(25 * scale)),
        (cx + int(16 * scale), cy - int(25 * scale)),
        (cx + int(28 * scale), cy + int(95 * scale)),
        (cx - int(24 * scale), cy + int(95 * scale)),
    ]
    draw.polygon(arm_poly, fill=(205, 22, 22, 255), outline=(12, 12, 14, 255), width=max(2, int(3 * scale)))

    # Clenched fist block + knuckle ridges
    fist_box = [
        cx - int(32 * scale),
        cy - int(72 * scale),
        cx + int(28 * scale),
        cy - int(20 * scale),
    ]
    draw.rounded_rectangle(
        fist_box,
        radius=max(6, int(10 * scale)),
        fill=(220, 28, 28, 255),
        outline=(12, 12, 14, 255),
        width=max(2, int(3 * scale)),
    )
    # Subtle highlight & finger dividers
    for i in range(3):
        fx = cx - int(16 * scale) + int(i * 15 * scale)
        draw.line(
            [(fx, cy - int(66 * scale)), (fx, cy - int(40 * scale))],
            fill=(15, 15, 18, 220),
            width=max(2, int(2.5 * scale)),
        )
    # Thumb wrap
    draw.rounded_rectangle(
        [cx - int(34 * scale), cy - int(46 * scale), cx - int(4 * scale), cy - int(24 * scale)],
        radius=max(4, int(6 * scale)),
        fill=(195, 20, 20, 255),
        outline=(12, 12, 14, 255),
        width=max(2, int(2.5 * scale)),
    )


def draw_wrestling_revolution_logo(
    draw: ImageDraw.Draw,
    top_left: Tuple[int, int],
    scale: float = 1.0,
) -> None:
    """Renders the signature WRESTLING REVOLUTION 3D ring apron logo matching reference art."""
    x0, y0 = top_left

    # Dark distressed arena apron banner across bottom band
    apron_top = y0 - int(18 * scale)
    draw.rectangle([0, apron_top, 1280, 720], fill=(8, 10, 14, 215))
    # Metallic silver/gold rope trim bar at apron top edge
    draw.rectangle([0, apron_top, 1280, apron_top + int(5 * scale)], fill=(235, 185, 55, 240))
    draw.rectangle([0, apron_top + int(5 * scale), 1280, apron_top + int(8 * scale)], fill=(25, 25, 30, 255))

    # Raised red fist emblem on far-left apron edge
    _draw_vector_fist_emblem(draw, (x0 + int(34 * scale), y0 + int(68 * scale)), scale=scale * 0.92)

    text_x = x0 + int(82 * scale)
    font_wr = _load_font(["impact.ttf", "arialbd.ttf"], int(66 * scale))
    font_rev = _load_font(["impact.ttf", "arialbd.ttf"], int(72 * scale))
    font_3d = _load_font(["RussoOne.ttf", "impact.ttf", "arialbd.ttf"], int(124 * scale))

    def draw_text_with_shadow(txt, pos, font, fill_color, shadow_color=(0, 0, 0, 245), stroke_w=4):
        x, y = pos
        for dx in range(-stroke_w, stroke_w + 1):
            for dy in range(-stroke_w, stroke_w + 1):
                if dx * dx + dy * dy <= stroke_w * stroke_w:
                    draw.text((x + dx, y + dy + 2), txt, font=font, fill=shadow_color)
        draw.text((x, y), txt, font=font, fill=fill_color)

    # Cream/olive distressed WRESTLING stacked above amber/gold REVOLUTION (matching reference apron)
    draw_text_with_shadow("WRESTLING", (text_x, y0 - int(4 * scale)), font_wr, (240, 236, 200, 255), stroke_w=max(2, int(4 * scale)))
    draw_text_with_shadow("REVOLUTION", (text_x, y0 + int(64 * scale)), font_rev, (238, 178, 36, 255), stroke_w=max(2, int(4 * scale)))

    # Extruded silver-white metallic "3D" block immediately to the right of the apron wordmark
    rev_box = draw.textbbox((text_x, y0 + int(64 * scale)), "REVOLUTION", font=font_rev)
    three_d_x = rev_box[2] + int(22 * scale)
    three_d_y = y0 + int(2 * scale)
    for depth in range(int(10 * scale), 0, -1):
        shade = 35 + depth * 6
        draw.text((three_d_x + depth, three_d_y + depth), "3D", font=font_3d, fill=(shade, shade + 4, shade + 10, 255))
    draw_text_with_shadow("3D", (three_d_x, three_d_y), font_3d, (235, 240, 248, 255), stroke_w=max(2, int(3 * scale)))


# Backward-compatible alias
draw_distressed_last_day_logo = draw_wrestling_revolution_logo


def apply_cinematic_grunge_branding(
    image_path: Path,
    episode_number: Optional[int] = None,
    badge_text: Optional[str] = None,
    output_path: Optional[Path] = None,
    badge_corner: str = "top_right",
    include_logo: bool = True,
    hook_badge_text: Optional[str] = None,
) -> Path:
    """Applies the Wrestling Revolution 3D ring-apron aesthetic (stencil logo, 3D badge, episode & hook)."""
    target = output_path or image_path

    with Image.open(image_path) as raw_img:
        img = raw_img.convert("RGBA").resize((1280, 720), Image.Resampling.LANCZOS)
        w, h = img.size

        overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)

        # Subtle dark top stadium vignette + crisp ring spotlights feel
        for y in range(0, int(h * 0.22)):
            alpha = int(125 * (1.0 - y / (h * 0.22)))
            draw.line([(0, y), (w, y)], fill=(6, 8, 12, alpha))

        # Draw Corner Episode Splatter Badge
        label = badge_text
        if not label and episode_number is not None:
            label = f"#{episode_number}"

        if label:
            ep_val = episode_number or 1
            color = _get_badge_color(ep_val)

            if badge_corner == "top_left":
                badge_center = (int(w * 0.12), int(h * 0.16))
            elif badge_corner == "bottom_right":
                badge_center = (int(w * 0.88), int(h * 0.82))
            else:  # top_right
                badge_center = (int(w * 0.90), int(h * 0.16))

            draw_paint_splatter_badge(
                draw=draw,
                center=badge_center,
                badge_text=label,
                color=color,
                badge_w=int(w * 0.16),
                badge_h=int(h * 0.18),
            )

        # Draw WRESTLING REVOLUTION 3D Ring Apron Logo along bottom band (only when base art lacks logo)
        if include_logo:
            logo_pos = (int(w * 0.03), int(h * 0.77))
            draw_wrestling_revolution_logo(draw=draw, top_left=logo_pos, scale=0.95)

        # Draw 2-3 Word Complementary Hook Badge cleanly tucked under top-right episode splatter (LDoE pattern)
        if hook_badge_text:
            hook_pos = (int(w * 0.77), int(h * 0.30)) if label else (int(w * 0.05), int(h * 0.76))
            draw_complementary_hook_badge(
                draw=draw,
                badge_text=hook_badge_text,
                pos=hook_pos,
            )

        result = Image.alpha_composite(img, overlay).convert("RGB")
        target.parent.mkdir(parents=True, exist_ok=True)
        result.save(target, "JPEG", quality=93, optimize=True)
        return target
