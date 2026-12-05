"""Generate crisp multi-resolution ULTRON OS icon assets (obsidian, gold, subtle crimson)."""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT_DIR / "assets"
UI_PUBLIC_DIR = ROOT_DIR / "ui" / "public"


def render_ultron_emblem(canvas_size: int = 1024) -> Image.Image:
    """Render a 4x-supersampled circular obsidian-gold-crimson neural ULTRON emblem."""
    c = canvas_size / 2.0
    img = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Outer soft ambient gold halo clipped cleanly within outer circle
    halo_layer = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    halo_draw = ImageDraw.Draw(halo_layer)
    outer_r = canvas_size * 0.455
    halo_draw.ellipse(
        (c - outer_r * 1.03, c - outer_r * 1.03, c + outer_r * 1.03, c + outer_r * 1.03),
        fill=(255, 184, 48, 48),
    )
    halo_layer = halo_layer.filter(ImageFilter.GaussianBlur(radius=canvas_size * 0.02))
    img.alpha_composite(halo_layer)

    # Main obsidian disc
    draw = ImageDraw.Draw(img)
    disc_r = canvas_size * 0.445
    draw.ellipse(
        (c - disc_r, c - disc_r, c + disc_r, c + disc_r),
        fill=(9, 10, 14, 255),
    )

    # Subtle radial inner dark gold/crimson depth
    depth_layer = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    depth_draw = ImageDraw.Draw(depth_layer)
    for step, alpha in [(0.38, 28), (0.28, 36), (0.18, 52)]:
        rr = canvas_size * step
        color = (255, 168, 40, alpha) if step > 0.2 else (232, 42, 56, alpha)
        depth_draw.ellipse((c - rr, c - rr, c + rr, c + rr), fill=color)
    depth_layer = depth_layer.filter(ImageFilter.GaussianBlur(radius=canvas_size * 0.035))
    img.alpha_composite(depth_layer)

    draw = ImageDraw.Draw(img)

    # Outer brushed gold rim
    draw.ellipse(
        (c - disc_r, c - disc_r, c + disc_r, c + disc_r),
        outline=(255, 188, 56, 255),
        width=max(6, int(canvas_size * 0.026)),
    )

    # Segmented futuristic orbital rings (gold + subtle crimson accents)
    ring1_r = canvas_size * 0.375
    ring1_box = (c - ring1_r, c - ring1_r, c + ring1_r, c + ring1_r)
    for start, end, col, w in [
        (-55, 45, (255, 214, 112, 235), int(canvas_size * 0.016)),
        (75, 165, (255, 184, 48, 210), int(canvas_size * 0.016)),
        (195, 285, (232, 42, 56, 225), int(canvas_size * 0.016)),
    ]:
        draw.arc(ring1_box, start=start, end=end, fill=col, width=max(4, w))

    ring2_r = canvas_size * 0.285
    ring2_box = (c - ring2_r, c - ring2_r, c + ring2_r, c + ring2_r)
    for start, end in [(10, 110), (140, 230), (260, 345)]:
        draw.arc(ring2_box, start=start, end=end, fill=(255, 184, 48, 175), width=max(3, int(canvas_size * 0.01)))

    # Neural node ring & filaments radiating from core
    angles_deg = [0, 45, 90, 135, 180, 225, 270, 315]
    outer_nodes: list[tuple[float, float]] = []
    mid_nodes: list[tuple[float, float]] = []
    for idx, deg in enumerate(angles_deg):
        rad = math.radians(deg)
        r_out = canvas_size * (0.335 if idx % 2 == 0 else 0.305)
        r_mid = canvas_size * 0.195
        ox, oy = c + r_out * math.cos(rad), c + r_out * math.sin(rad)
        mx, my = c + r_mid * math.cos(rad + 0.18), c + r_mid * math.sin(rad + 0.18)
        outer_nodes.append((ox, oy))
        mid_nodes.append((mx, my))

        draw.line((c, c, mx, my), fill=(255, 184, 48, 140), width=max(2, int(canvas_size * 0.007)))
        draw.line((mx, my, ox, oy), fill=(255, 214, 112, 185), width=max(2, int(canvas_size * 0.007)))

    for idx in range(len(mid_nodes)):
        nxt = (idx + 1) % len(mid_nodes)
        draw.line(
            (mid_nodes[idx][0], mid_nodes[idx][1], mid_nodes[nxt][0], mid_nodes[nxt][1]),
            fill=(232, 42, 56, 135) if idx % 3 == 0 else (255, 184, 48, 125),
            width=max(2, int(canvas_size * 0.0055)),
        )

    # Draw node dots
    for idx, (ox, oy) in enumerate(outer_nodes):
        nr = canvas_size * 0.017
        node_col = (232, 42, 56, 255) if idx in (1, 5) else (255, 214, 112, 255)
        draw.ellipse((ox - nr, oy - nr, ox + nr, oy + nr), fill=node_col)

    for mx, my in mid_nodes:
        nr = canvas_size * 0.013
        draw.ellipse((mx - nr, my - nr, mx + nr, my + nr), fill=(255, 198, 74, 245))

    # Central crimson-gold reactor core glow + bright golden core orb
    core_glow = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    cg_draw = ImageDraw.Draw(core_glow)
    cr_halo = canvas_size * 0.155
    cg_draw.ellipse((c - cr_halo, c - cr_halo, c + cr_halo, c + cr_halo), fill=(232, 42, 56, 185))
    cr_mid = canvas_size * 0.11
    cg_draw.ellipse((c - cr_mid, c - cr_mid, c + cr_mid, c + cr_mid), fill=(255, 184, 48, 225))
    core_glow = core_glow.filter(ImageFilter.GaussianBlur(radius=canvas_size * 0.025))
    img.alpha_composite(core_glow)

    draw = ImageDraw.Draw(img)
    cr_ring = canvas_size * 0.115
    draw.ellipse(
        (c - cr_ring, c - cr_ring, c + cr_ring, c + cr_ring),
        fill=(18, 12, 10, 255),
        outline=(255, 206, 92, 255),
        width=max(3, int(canvas_size * 0.012)),
    )
    cr_inner = canvas_size * 0.072
    draw.ellipse(
        (c - cr_inner, c - cr_inner, c + cr_inner, c + cr_inner),
        fill=(255, 224, 138, 255),
        outline=(232, 42, 56, 230),
        width=max(2, int(canvas_size * 0.008)),
    )

    return img


def generate_all() -> tuple[Path, Path, Path]:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    UI_PUBLIC_DIR.mkdir(parents=True, exist_ok=True)

    master = render_ultron_emblem(1024)
    png_256 = master.resize((256, 256), Image.Resampling.LANCZOS)

    png_path = ASSETS_DIR / "ultron.png"
    ico_path = ASSETS_DIR / "ultron.ico"
    ui_logo_path = UI_PUBLIC_DIR / "ultron-logo.png"

    png_256.save(png_path, format="PNG")
    png_256.save(ui_logo_path, format="PNG")
    master.save(
        ico_path,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    return png_path, ico_path, ui_logo_path


if __name__ == "__main__":
    p_png, p_ico, p_ui = generate_all()
    print(f"Generated: {p_png}")
    print(f"Generated: {p_ico}")
    print(f"Generated: {p_ui}")
