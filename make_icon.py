"""Generate anycam.ico: a lens aperture badge, rendered by supersampling for clean small sizes."""
from PIL import Image, ImageDraw

S = 4  # supersample factor
CANVAS = 1024
R = CANVAS * S


def rounded_bg(size, radius_ratio=0.22):
    """Vertical navy gradient inside a rounded square."""
    img = Image.new("RGB", (size, size), (14, 20, 27))
    d = ImageDraw.Draw(img)
    for y in range(size):
        t = y / max(size - 1, 1)
        r = int(16 + (28 - 16) * t)
        g = int(24 + (44 - 24) * t)
        b = int(34 + (62 - 34) * t)
        d.line([(0, y), (size, y)], fill=(r, g, b))
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, size - 1, size - 1], radius=int(size * radius_ratio), fill=255)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(img, (0, 0), mask)
    return out


def aperture(size):
    """Six aperture blades leaving a hexagonal opening, plus a thin lens ring."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = size / 2
    ring_r = size * 0.435
    blade_r = size * 0.345
    hole_r = size * 0.132

    # lens ring
    d.ellipse([c - ring_r, c - ring_r, c + ring_r, c + ring_r],
              outline=(150, 185, 255, 120), width=max(2, int(size * 0.016)))

    # blades: each is a triangle swept around the centre, coloured along a blue -> cyan ramp
    import math
    for i in range(6):
        a0 = math.radians(60 * i - 90)
        a1 = math.radians(60 * (i + 1) - 90)
        mid = (a0 + a1) / 2
        # outer arc corners, inner corners pushed out to form the hexagon hole
        p_outer0 = (c + blade_r * math.cos(a0), c + blade_r * math.sin(a0))
        p_outer1 = (c + blade_r * math.cos(a1), c + blade_r * math.sin(a1))
        p_in0 = (c + hole_r * math.cos(a0 + math.radians(12)), c + hole_r * math.sin(a0 + math.radians(12)))
        p_in1 = (c + hole_r * math.cos(a1 - math.radians(12)), c + hole_r * math.sin(a1 - math.radians(12)))
        t = i / 5
        col = (int(47 + (34 - 47) * t), int(110 + (211 - 110) * t), int(237 + (238 - 237) * t), 235)
        d.polygon([p_in0, p_in1, p_outer1, p_outer0], fill=col)
        # thin dark separation between blades
        d.line([p_in0, p_outer0], fill=(10, 14, 20, 200), width=max(1, int(size * 0.012)))

    # soft centre glow in the opening
    d.ellipse([c - hole_r * 0.62, c - hole_r * 0.62, c + hole_r * 0.62, c + hole_r * 0.62],
              fill=(240, 248, 255, 235))
    return img


def build():
    bg = rounded_bg(R).resize((R, R), Image.LANCZOS)
    icon = Image.alpha_composite(bg, aperture(R))
    sizes = [256, 128, 64, 48, 32, 24, 16]
    masters = [icon.resize((s, s), Image.LANCZOS) for s in sizes]
    masters[0].save("anycam.ico", format="ICO", sizes=[(s, s) for s in sizes])
    masters[0].save("_icon_preview.png")
    print("wrote anycam.ico", [m.size for m in masters])


if __name__ == "__main__":
    build()
