#!/usr/bin/env python3
"""Generate the bezel PNGs for the shipped overlay paks.

The libretro presenter draws a core frame with aspect-fit geometry from
foundation/src/display/unifrog_presenter.c: scaled_rect() scales to the
framebuffer, keeps the aspect ratio with integer division and centres the
result. The bars that leaves around the game are what a bezel has to cover, so
each bezel here is drawn for exactly one source resolution.

Run from the repository root:

    python3 tools/gen-overlays.py

It rewrites paks/overlay-*/frame.png and prints how much of the screen each
bezel covers. The PNGs are committed; this script is for regenerating them or
adding another system.
"""

import struct
import zlib

SCREEN_W = 320
SCREEN_H = 240
PAK_ROOT = "paks"

# Frames that are drawn instead of bars (the core fills the whole screen).
THIN_FRAME = 5

# name, source resolution, pak folder, title, band, accent, thin frame
SYSTEMS = [
    ("gba", (240, 160), "overlay-gba", "GBA", (43, 39, 64), (122, 110, 224), 0),
    ("gb", (160, 144), "overlay-gb", "GB", (74, 79, 53), (155, 188, 15), 0),
    ("gbc", (160, 144), "overlay-gbc", "GBC", (31, 63, 58), (47, 214, 176), 0),
    ("gg", (160, 144), "overlay-gg", "Game Gear", (35, 38, 43), (74, 95, 174), 0),
    ("nes", (256, 240), "overlay-nes", "NES", (42, 42, 42), (214, 43, 43), 0),
    ("snes", (256, 224), "overlay-snes", "SNES", (58, 42, 47), (141, 108, 192), 0),
    ("genesis", (320, 224), "overlay-genesis", "Genesis", (31, 35, 43),
     (43, 127, 214), 0),
    ("pce", (256, 240), "overlay-pce", "PC Engine", (47, 42, 31), (224, 160, 43), 0),
    ("psx", (320, 240), "overlay-psx", "PSX", (35, 38, 43), (127, 138, 153),
     THIN_FRAME),
    ("atari2600", (160, 192), "overlay-atari2600", "Atari 2600", (51, 38, 28),
     (217, 138, 43), 0),
    ("lynx", (160, 102), "overlay-lynx", "Lynx", (43, 43, 43), (224, 90, 31), 0),
    ("ngp", (160, 152), "overlay-ngp", "NGP", (38, 38, 43), (63, 143, 208), 0),
]

EDGE = (12, 14, 18, 255)


def fit(src_w, src_h):
    """Mirror scaled_rect() with UNIFROG_PRESENT_KEEP_ASPECT."""
    if SCREEN_W * src_h > SCREEN_H * src_w:
        w = SCREEN_H * src_w // src_h
        h = SCREEN_H
    else:
        w = SCREEN_W
        h = SCREEN_W * src_h // src_w
    return (SCREEN_W - w) // 2, (SCREEN_H - h) // 2, w, h


def blank():
    return [[(0, 0, 0, 0)] * SCREEN_W for _ in range(SCREEN_H)]


def fill(px, x0, y0, x1, y1, colour):
    for y in range(max(0, y0), min(SCREEN_H, y1)):
        row = px[y]
        for x in range(max(0, x0), min(SCREEN_W, x1)):
            row[x] = colour


def lighten(colour, amount):
    return tuple(min(255, c + amount) for c in colour[:3]) + (255,)


def darken(colour, amount):
    return tuple(max(0, c - amount) for c in colour[:3]) + (255,)


def draw_bars(px, gx, gy, gw, gh, band, accent):
    """Cover the letterbox around the game rect and outline its edges."""
    fill(px, 0, 0, SCREEN_W, gy, band)
    fill(px, 0, gy + gh, SCREEN_W, SCREEN_H, band)
    fill(px, 0, gy, gx, gy + gh, band)
    fill(px, gx + gw, gy, SCREEN_W, gy + gh, band)

    # 1px outer edge so the bezel has a border against the screen rim.
    fill(px, 0, 0, SCREEN_W, 1, EDGE)
    fill(px, 0, SCREEN_H - 1, SCREEN_W, SCREEN_H, EDGE)
    fill(px, 0, 0, 1, SCREEN_H, EDGE)
    fill(px, SCREEN_W - 1, 0, SCREEN_W, SCREEN_H, EDGE)

    # Accent line hugging the game window, then a darker step just above it.
    if gy > 2:
        fill(px, 0, gy - 1, SCREEN_W, gy, accent)
        fill(px, 0, gy - 3, SCREEN_W, gy - 1, darken(band, 12))
    if gy + gh < SCREEN_H - 2:
        fill(px, 0, gy + gh, SCREEN_W, gy + gh + 1, accent)
        fill(px, 0, gy + gh + 1, SCREEN_W, gy + gh + 3, darken(band, 12))
    if gx > 2:
        fill(px, gx - 1, 0, gx, SCREEN_H, accent)
        fill(px, gx - 3, 0, gx - 1, SCREEN_H, darken(band, 12))
    if gx + gw < SCREEN_W - 2:
        fill(px, gx + gw, 0, gx + gw + 1, SCREEN_H, accent)
        fill(px, gx + gw + 1, 0, gx + gw + 3, SCREEN_H, darken(band, 12))

    # Corner marks on the bezel, skipping the window edges.
    for cx, cy in ((4, 4), (SCREEN_W - 12, 4), (4, SCREEN_H - 12),
                   (SCREEN_W - 12, SCREEN_H - 12)):
        if cy + 8 > gy and cy < gy + gh and cx + 8 > gx and cx < gx + gw:
            continue
        fill(px, cx, cy, cx + 8, cy + 1, lighten(accent, 20))
        fill(px, cx, cy, cx + 1, cy + 8, lighten(accent, 20))


def draw_thin_frame(px, band, accent):
    """A decorative frame for cores that fill the screen."""
    t = THIN_FRAME
    fill(px, 0, 0, SCREEN_W, t, band)
    fill(px, 0, SCREEN_H - t, SCREEN_W, SCREEN_H, band)
    fill(px, 0, 0, t, SCREEN_H, band)
    fill(px, SCREEN_W - t, 0, SCREEN_W, SCREEN_H, band)
    fill(px, t - 1, t - 1, SCREEN_W - t + 1, t, accent)
    fill(px, t - 1, SCREEN_H - t, SCREEN_W - t + 1, SCREEN_H - t + 1, accent)
    fill(px, t - 1, t - 1, t, SCREEN_H - t + 1, accent)
    fill(px, SCREEN_W - t, t - 1, SCREEN_W - t + 1, SCREEN_H - t + 1, accent)
    fill(px, 0, 0, SCREEN_W, 1, EDGE)
    fill(px, 0, SCREEN_H - 1, SCREEN_W, SCREEN_H, EDGE)
    fill(px, 0, 0, 1, SCREEN_H, EDGE)
    fill(px, SCREEN_W - 1, 0, SCREEN_W, SCREEN_H, EDGE)


def write_png(path, px):
    raw = b"".join(b"\x00" + b"".join(bytes(p) for p in row) for row in px)

    def chunk(tag, body):
        return (struct.pack(">I", len(body)) + tag + body +
                struct.pack(">I", zlib.crc32(tag + body) & 0xffffffff))

    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", SCREEN_W, SCREEN_H, 8, 6,
                                      0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(raw, 9)) +
           chunk(b"IEND", b""))
    with open(path, "wb") as handle:
        handle.write(png)
    return len(png)


def main():
    for name, (src_w, src_h), pak, title, colour, accent_colour, thin in SYSTEMS:
        band = tuple(colour) + (255,)
        accent = tuple(accent_colour) + (255,)
        gx, gy, gw, gh = fit(src_w, src_h)
        px = blank()
        if thin:
            draw_thin_frame(px, band, accent)
        else:
            draw_bars(px, gx, gy, gw, gh, band, accent)
        interesting = sum(1 for row in px for p in row if p[3] >= 128)
        size = write_png("%s/%s/frame.png" % (PAK_ROOT, pak), px)
        with open("%s/%s/overlay.ini" % (PAK_ROOT, pak), "w") as ini:
            ini.write(
                "# UniFrog game overlay pak: %s bezel for %dx%d cores.\n"
                "# Select it on the device: Config -> Custom -> Game Overlay "
                "-> %s.\n"
                "# frame.png covers the letterbox the presenter leaves around a\n"
                "# %dx%d frame on this 320x240 screen, so the game window stays\n"
                "# untouched. Generated by tools/gen-overlays.py.\n"
                "title=%s\nimage=frame.png\n"
                % (title, src_w, src_h, title, src_w, src_h, title))
        print("%-11s %4dx%-4d -> window %3d,%3d %3dx%-3d  bezel %5d px  "
              "PNG %4d B" % (name, src_w, src_h, gx, gy, gw, gh,
                             interesting, size))


if __name__ == "__main__":
    main()
