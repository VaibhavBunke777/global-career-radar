#!/usr/bin/env python3
"""Generate custom radar AppIcon.icns for Global Career Radar.app using pure Python + sips + iconutil."""

import math
import os
from pathlib import Path
import shutil
import struct
import subprocess
import zlib


def write_png(path: Path, width: int, height: int, rgba: bytearray) -> None:
    def chunk(chunk_type: bytes, data: bytes) -> bytes:
        c = chunk_type + data
        return struct.pack("!I", len(data)) + c + struct.pack("!I", zlib.crc32(c) & 0xFFFFFFFF)

    raw_rows = bytearray()
    stride = width * 4
    for y in range(height):
        raw_rows.append(0)
        raw_rows.extend(rgba[y * stride : (y + 1) * stride])

    ihdr = struct.pack("!IIBBBBB", width, height, 8, 6, 0, 0, 0)
    idat = zlib.compress(bytes(raw_rows), level=6)
    png_bytes = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")
    path.write_bytes(png_bytes)


def render_radar_icon(size: int = 1024) -> bytearray:
    buf = bytearray(size * size * 4)
    half = size / 2.0
    corner = size * 0.225
    margin = size * 0.04
    limit = half - margin - corner

    pings = [
        (0.24 * half, -0.32 * half, 16, 185, 129),   # emerald ping
        (-0.36 * half, 0.22 * half, 59, 130, 246),   # blue ping
        (0.45 * half, 0.26 * half, 34, 211, 238),    # cyan ping
    ]

    for y in range(size):
        dy = y - half
        for x in range(size):
            dx = x - half
            idx = (y * size + x) * 4

            # Signed distance to rounded square icon mask
            qx = max(abs(dx) - limit, 0.0)
            qy = max(abs(dy) - limit, 0.0)
            sdf = math.hypot(qx, qy) - corner
            if sdf > 1.0:
                continue  # transparent outside rounded icon

            alpha = 255 if sdf <= 0 else int(max(0.0, min(1.0, 1.0 - sdf)) * 255)

            # Dark obsidian gradient backdrop (#090B10 -> #101624)
            grad = y / size
            r = 9.0 + 9.0 * grad
            g = 11.0 + 13.0 * grad
            b = 16.0 + 24.0 * grad

            dist = math.hypot(dx, dy)
            max_r = half * 0.72

            # Subtle radial glow
            if dist < max_r:
                glow = (1.0 - dist / max_r) * 0.14
                r += 20 * glow
                g += 90 * glow
                b += 190 * glow

            # Sweep wedge (upper-right quadrant)
            angle = math.degrees(math.atan2(-dy, dx))  # -180..180, 0 is +x, 90 is up
            sweep_diff = (52.0 - angle) % 360.0
            if dist < max_r and 0.0 <= sweep_diff <= 65.0:
                intensity = (1.0 - sweep_diff / 65.0) ** 1.6
                r += 16 * intensity * 0.45
                g += 185 * intensity * 0.45
                b += 129 * intensity * 0.45

            # Sweep leading edge line
            if dist < max_r and sweep_diff < 1.8:
                r, g, b = 52.0, 211.0, 153.0

            # Concentric radar rings
            for ring_frac in (0.28, 0.52, 0.72):
                ring_r = half * ring_frac
                if abs(dist - ring_r) < size * 0.0045:
                    r = min(255.0, r + 45)
                    g = min(255.0, g + 115)
                    b = min(255.0, b + 205)

            # Crosshair axes
            if dist < max_r and (abs(dx) < size * 0.0025 or abs(dy) < size * 0.0025):
                r = min(255.0, r + 24)
                g = min(255.0, g + 45)
                b = min(255.0, b + 80)

            # Center hub dot
            if dist < size * 0.025:
                r, g, b = 96.0, 165.0, 250.0

            # Ping targets with soft halo
            for px, py, pr, pg, pb in pings:
                pd = math.hypot(dx - px, dy - py)
                if pd < size * 0.020:
                    r, g, b = float(pr), float(pg), float(pb)
                elif pd < size * 0.055:
                    halo = (1.0 - pd / (size * 0.055)) * 0.55
                    r = r * (1 - halo) + pr * halo
                    g = g * (1 - halo) + pg * halo
                    b = b * (1 - halo) + pb * halo

            # Crisp 1px-ish inner rim border
            if -size * 0.006 <= sdf <= 0.0:
                r = min(255.0, r + 28)
                g = min(255.0, g + 40)
                b = min(255.0, b + 65)

            buf[idx] = int(max(0, min(255, r)))
            buf[idx + 1] = int(max(0, min(255, g)))
            buf[idx + 2] = int(max(0, min(255, b)))
            buf[idx + 3] = alpha

    return buf


def build_icns() -> None:
    app_root = Path(__file__).resolve().parents[1]
    res_dir = app_root / "Global Career Radar.app" / "Contents" / "Resources"
    res_dir.mkdir(parents=True, exist_ok=True)

    work_dir = app_root / "data" / "_icon_build"
    iconset_dir = work_dir / "AppIcon.iconset"
    shutil.rmtree(work_dir, ignore_errors=True)
    iconset_dir.mkdir(parents=True, exist_ok=True)

    master_png = work_dir / "master_1024.png"
    rgba = render_radar_icon(1024)
    write_png(master_png, 1024, 1024, rgba)

    sizes = [
        (16, "icon_16x16.png"),
        (32, "icon_16x16@2x.png"),
        (32, "icon_32x32.png"),
        (64, "icon_32x32@2x.png"),
        (128, "icon_128x128.png"),
        (256, "icon_128x128@2x.png"),
        (256, "icon_256x256.png"),
        (512, "icon_256x256@2x.png"),
        (512, "icon_512x512.png"),
        (1024, "icon_512x512@2x.png"),
    ]
    for px, fname in sizes:
        subprocess.run(
            ["sips", "-z", str(px), str(px), str(master_png), "--out", str(iconset_dir / fname)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    out_icns = res_dir / "AppIcon.icns"
    subprocess.run(["iconutil", "-c", "icns", str(iconset_dir), "-o", str(out_icns)], check=True)
    shutil.rmtree(work_dir, ignore_errors=True)
    print(f"Built {out_icns} ({out_icns.stat().st_size} bytes)")


if __name__ == "__main__":
    build_icns()
