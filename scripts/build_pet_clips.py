"""Build studio-grade matted `pet.webp` head-patting clips using CPU BiRefNet.

Reuses the exact matting, foreground color decontamination, outward RGB bleed,
temporal fringe smoothing, and keyboard/mouse preservation pipeline from
`scripts/rebuild_skins_birefnet.py`, so `pet.webp` transitions seamlessly from
`idle.webp` with zero border flicker or brightness jump.

Usage:
  python scripts/build_pet_clips.py --workers 3 --threads 4
  python scripts/build_pet_clips.py --skins goga_king --workers 3 --threads 4
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import os
import shutil
import time
from typing import Any

import cv2
import numpy as np
from PIL import Image

import rebuild_skins_birefnet as rb

ROOT = rb.ROOT
RAW_ROOT = rb.RAW_ROOT
SKINS_ROOT = rb.SKINS_ROOT

# Default source mapping from D:\pet\素材 for the first batch
DEFAULT_SOURCES: dict[str, str] = {
    "piggy": r"D:\pet\素材\固定机位下人物享受摸头的乖巧神态.mp4",
    "bear": r"D:\pet\素材\固定机位下人物享受摸头的乖巧神态 (1).mp4",
    "christmas": r"D:\pet\素材\固定机位下人物享受摸头的乖巧神态 (2).mp4",
    "christmas_sweater": r"D:\pet\素材\固定机位下人物享受摸头的乖巧神态 (3).mp4",
    "suit": r"D:\pet\素材\固定机位下人物享受摸头的乖巧神态 (4).mp4",
}

# Exact desk lines for piggy & bear (matching their poster.webp)
EXTRA_DESK_Y: dict[str, int] = {
    "piggy": 592,
    "bear": 588,
}


def build_static_kb_mouse_mask(skin_id: str, bgr0: np.ndarray) -> tuple[np.ndarray, int]:
    """Return (kb_and_mouse_alpha_720, desk_y) matching the existing skin's exact silhouette."""
    h, w = bgr0.shape[:2]
    if skin_id in rb.SKIN_SPECS:
        spec = rb.SKIN_SPECS[skin_id]
        desk_y = int(spec["desk_y"])
        kb_alpha = rb.build_kb_mask(h, w, spec["kb_poly"])
        if spec["mouse_mode"] == "grabcut":
            mouse_alpha, _ = rb.extract_grabcut_mouse_mask(bgr0, desk_y, spec["mouse_box"])
        else:
            mouse_alpha, _ = rb.build_ellipse_mouse_mask(h, w, spec["mouse_ellipse"])
        return np.maximum(kb_alpha, mouse_alpha), desk_y

    # For piggy & bear (no SKIN_SPECS entry), derive exact static keyboard+mouse silhouette
    # directly from the skin's existing canonical poster.webp below desk_y -> 100% seam match!
    poster_path = os.path.join(SKINS_ROOT, skin_id, "poster.webp")
    poster_a = np.array(Image.open(poster_path).convert("RGBA"))[:, :, 3].astype(np.float32) / 255.0
    a720 = cv2.resize(poster_a, (w, h), interpolation=cv2.INTER_CUBIC)
    a720 = np.clip(a720, 0.0, 1.0)
    desk_y = EXTRA_DESK_Y.get(skin_id, 592)
    static_mask = np.zeros((h, w), dtype=np.float32)
    static_mask[desk_y:, :] = a720[desk_y:, :]
    # Slightly soften transition right at desk_y so wrists blend seamlessly
    ramp = np.linspace(0.0, 1.0, 8, dtype=np.float32)[:, None]
    static_mask[desk_y:desk_y + 8, :] *= ramp
    return static_mask, desk_y


def compute_gain_match(bgr0: np.ndarray, skin_id: str) -> float:
    """Match exposure gently to existing poster.webp so idle <-> pet never flickers."""
    poster_path = os.path.join(SKINS_ROOT, skin_id, "poster.webp")
    if not os.path.isfile(poster_path):
        return 1.0
    poster = np.array(Image.open(poster_path).convert("RGBA"))
    f0_rgb = cv2.resize(cv2.cvtColor(bgr0, cv2.COLOR_BGR2RGB), (poster.shape[1], poster.shape[0]), interpolation=cv2.INTER_AREA)
    mask = (poster[:, :, 3] > 235)
    # Focus on upper body + face (avoid keyboard highlights)
    mask[int(poster.shape[0] * 0.78):, :] = False
    if mask.sum() < 500:
        return 1.0
    m_poster = float(poster[mask, :3].mean())
    m_vid = float(f0_rgb[mask].mean())
    if m_vid < 10.0:
        return 1.0
    gain = m_poster / m_vid
    return float(np.clip(gain, 0.92, 1.08))


def build_pet_clip(skin_id: str, src_path: str, pool: ProcessPoolExecutor | None) -> Image.Image:
    t0 = time.perf_counter()
    raw_dir = os.path.join(RAW_ROOT, skin_id)
    out_dir = os.path.join(SKINS_ROOT, skin_id)
    os.makedirs(raw_dir, exist_ok=True)
    os.makedirs(out_dir, exist_ok=True)

    # Archive source into raw_videos/<skin_id>/pet.mp4
    archived_mp4 = os.path.join(raw_dir, "pet.mp4")
    if os.path.abspath(src_path) != os.path.abspath(archived_mp4):
        shutil.copy2(src_path, archived_mp4)

    print(f"\n========== Building pet.webp for {skin_id} ==========", flush=True)
    raw_frames = rb.load_video_frames(archived_mp4)
    n_raw = len(raw_frames)
    # Subsample 121-frame 5s video cleanly by 2x -> 61 smooth frames (~12fps native, played at 16fps)
    step = 2 if n_raw >= 90 else 1
    frames = raw_frames[::step]
    if frames[-1] is not raw_frames[-1] and len(frames) < 70:
        frames.append(raw_frames[-1])

    bgr0 = frames[0]
    static_kb_mouse, desk_y = build_static_kb_mouse_mask(skin_id, bgr0)
    gain = compute_gain_match(bgr0, skin_id)
    print(f"    raw={n_raw} -> sampled={len(frames)} frames, desk_y={desk_y}, gain={gain:.3f}", flush=True)

    bi_alphas = rb.infer_batch(frames, pool, f"{skin_id}/pet")

    # Combine BiRefNet foreground with static keyboard + mouse silhouette
    combined: list[np.ndarray] = []
    for f, bi in zip(frames, bi_alphas):
        a = np.maximum(bi, static_kb_mouse)
        # Clean stray white studio table pixels outside keyboard/mouse below desk_y
        # while keeping BiRefNet wrists/hands solidly intact
        a = np.clip((a - 0.04) / 0.92, 0.0, 1.0).astype(np.float32)
        # Suppress faint residual bright studio shadow below bottom of keyboard (y > 702)
        if a.shape[0] > 704:
            a[704:, :] *= (static_kb_mouse[704:, :] > 0.05).astype(np.float32)
        combined.append(a)

    # 3-frame temporal fringe smoothing (zero edge shimmer)
    n = len(combined)
    smoothed: list[np.ndarray] = []
    for i in range(n):
        prev_a = combined[max(0, i - 1)]
        cur_a = combined[i]
        next_a = combined[min(n - 1, i + 1)]
        fringe = (cur_a > 0.02) & (cur_a < 0.95)
        avg = (prev_a + cur_a * 2.0 + next_a) * 0.25
        out_a = cur_a.copy()
        out_a[fringe] = avg[fringe]
        smoothed.append(out_a)

    pil_frames = [rb.decontam_and_downsample(f, a, gain_match=gain) for f, a in zip(frames, smoothed)]

    out_webp = os.path.join(out_dir, "pet.webp")
    pil_frames[0].save(
        out_webp,
        save_all=True,
        append_images=pil_frames[1:],
        duration=62,
        loop=0,
        lossless=False,
        quality=86,
        method=4,
    )

    # Update meta.json with smooth petting playback parameters
    meta_path = os.path.join(out_dir, "meta.json")
    if os.path.isfile(meta_path):
        with open(meta_path, "r", encoding="utf-8") as mf:
            meta = json.load(mf)
        meta["pet_fps"] = 16.0
        meta["pet_loop_start"] = 18.0
        with open(meta_path, "w", encoding="utf-8") as mf:
            json.dump(meta, mf, ensure_ascii=False, indent=2)

    elapsed = time.perf_counter() - t0
    kb_size = os.path.getsize(out_webp) / 1024.0
    print(f"    -> saved {out_webp} ({kb_size:.0f} KB, {len(pil_frames)} frames) in {elapsed:.1f}s", flush=True)

    # Build 3-frame checkerboard verification strip (f0, mid-smile, late-smile)
    picks = [0, min(len(pil_frames) - 1, 26), min(len(pil_frames) - 1, 48)]
    strip = np.hstack([rb.render_on_checkerboard(pil_frames[idx], sz=240) for idx in picks])
    return Image.fromarray(strip)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--skins", nargs="+", default=list(DEFAULT_SOURCES.keys()))
    parser.add_argument("--source", default="", help="Optional explicit mp4 path when building a single skin")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--verify-out", default="")
    args = parser.parse_args()

    pool: ProcessPoolExecutor | None = None
    if args.workers > 1:
        pool = ProcessPoolExecutor(
            max_workers=args.workers,
            initializer=rb._init_worker,
            initargs=(rb.DEFAULT_MODEL, args.threads),
        )
    else:
        rb._init_worker(rb.DEFAULT_MODEL, args.threads)

    rows = []
    try:
        for sid in args.skins:
            if args.source and len(args.skins) == 1:
                src = args.source
            else:
                src = DEFAULT_SOURCES.get(sid) or os.path.join(RAW_ROOT, sid, "pet.mp4")
            if not os.path.isfile(src):
                print(f"[SKIP] No petting video found for {sid}: {src}", flush=True)
                continue
            rows.append(np.array(build_pet_clip(sid, src, pool)))
    finally:
        if pool is not None:
            pool.shutdown(wait=True)

    if rows and args.verify_out:
        os.makedirs(os.path.dirname(args.verify_out), exist_ok=True)
        Image.fromarray(np.vstack(rows)).save(args.verify_out)
        print(f"\nSaved verification sheet -> {args.verify_out}", flush=True)


if __name__ == "__main__":
    main()
