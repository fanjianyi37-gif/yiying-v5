"""Reject near-duplicate evidence, never infer lighting or fabric transparency."""
from __future__ import annotations

from functools import lru_cache
import math
import numpy as np

from . import media
from .core import Problem


VERSION = "rgb96-block8-v1"
_COUNT = 24
_SIZE = 96
_LIMIT = 12.0  # material_plan never uses more source seconds than this.


def _source(a, start, end):
    if a.get("type") == "image":
        start = end = 0.
    elif (a.get("type") != "video" or not all(math.isfinite(t) for t in (start, end))
          or not 0 <= start < end <= a["duration"] + .001):
        raise Problem("光线对照的原片区间无效，请重新选择顺光与逆光镜头。", 409)
    else:
        end = min(end, start + _LIMIT, a["duration"])
    return (media.media_path(a), a.get("work_sha") or a["sha"], a["type"],
            float(start), float(end))


def _label(source):
    _, _, kind, start, end = source
    return "照片" if kind == "image" else f"{start:g}–{end:g} 秒"


def _frames(source):
    path, _, kind, start, end = source
    args, chain, count = [], "", 1
    if kind == "video":
        count = _COUNT
        seconds = end - start
        args = ["-ss", f"{start:.6f}", "-t", f"{seconds:.6f}"]
        # Bound the decoder and trim before sampling. No output overlays, TTS or frozen tail.
        chain = (f"trim=end={seconds:.6f},setpts=PTS-STARTPTS,"
                 f"fps={count/seconds:.9f}:start_time=0:round=up:eof_action=pass,")
    try:
        raw = media.ff(*args, *media.ff_input(path), "-map", "0:v:0", "-an", "-sn", "-dn",
                       "-vf", chain + "scale=96:96:flags=area,format=rgb24",
                       "-frames:v", str(count), "-pix_fmt", "rgb24", "-f", "rawvideo",
                       "pipe:1", timeout=12)
    except media.Problem as exc:
        raise Problem("未能读取光线对照，请核对原片能否播放，缩短区间或更换素材后重试。", 409) from exc
    if not raw or len(raw) % (_SIZE * _SIZE * 3):
        raise Problem("光线对照没有可比较的完整画面，请核对原片起止秒点或换片。", 409)
    return np.frombuffer(raw, np.uint8).reshape(-1, _SIZE, _SIZE, 3)


def _metrics(left, right):
    # Compare matched relative positions, including pairs with unlike durations and photos.
    n = max(len(left), len(right))
    def align(frames):
        return frames[np.linspace(0, len(frames)-1, n).round().astype(int)].astype(np.float32)
    lhs, rhs = align(left), align(right)
    diff = lhs - rhs
    delta = np.abs(diff)
    blocks = delta.reshape(n, 12, 8, 12, 8, 3).mean(axis=(2, 4, 5))
    central = blocks[:, 2:-2, 2:-2]
    # A thin caption in any position, a single flash or a mirrored copy is insufficient.
    central_mean = float(np.median(central.mean(axis=(1, 2))))
    local = float(np.median(np.max(central, axis=(1, 2))))
    full_mean = float(np.median(delta.mean(axis=(1, 2, 3))))
    offset = np.median(diff, axis=(1, 2), keepdims=True)
    residual = float(np.median(np.abs(diff - offset).mean(axis=(1, 2, 3))))
    changed_rows = float(np.median((delta.mean(axis=(2, 3)) > 1.5).sum(axis=1)))
    flipped = float(np.median(np.abs(lhs - rhs[:, :, ::-1]).mean(axis=(1, 2, 3))))
    same = central_mean <= 1.25 and local <= 5 and full_mean <= 1.5
    uncertain = ((central_mean <= 1.7 and local <= 5) or
                 (central_mean <= .45 and full_mean <= .6) or
                 residual <= .6 or changed_rows <= 12 or flipped <= 1.25)
    return ("duplicate" if same else "uncertain" if uncertain else "distinct",
            len(left), len(right), full_mean, central_mean, local)


@lru_cache(maxsize=128)
def _compare(version, left, right):
    # Cache metrics only, never the frames, permission, sign-off or file verification.
    return _metrics(_frames(left), _frames(right))


def check(ranges, *, verified=False):
    """Check two (asset, start, end) tuples. 'verified' requires a fresh verify_work per asset."""
    left, right = (_source(*item) for item in ranges)
    if not verified:
        for asset in {a["id"]: a for a, _, _ in ranges}.values():
            media.verify_work(asset)
    status, n1, n2, full_mean, central_mean, local = _compare(VERSION, left, right)
    if status != "distinct":
        reason = ("两段画面几乎相同" if status == "duplicate"
                  else "两段的主要画面过于接近，局部差异不足以核对透度")
        raise Problem(f"顺光 {_label(left)}与逆光 {_label(right)}的光线对照暂停。{reason}。"
                      "请更换镜头或补拍同一部位，只有袖口画面可另建细节题。已确认的作品请先建立修订。", 409)
    return dict(algorithm=VERSION, status="未发现近似重复", samples=[n1, n2],
                source_ranges=[list(left[-2:]), list(right[-2:])], full_mean=full_mean,
                central_mean=central_mean, central_local=local)


@lru_cache(maxsize=512)
def _header_digest(path, asset_id, expected, stat_key):
    """Only for a legacy library hint. Actual handoff always re-reads every work file."""
    media.verify_work(dict(id=asset_id, file=path.name, work_sha=expected))


def legacy_hint(ranges):
    """Missing or obsolete receipt. Decode once per pair, even across many old versions."""
    for asset, _, _ in ranges:
        path = media.media_path(asset)
        stat = path.stat()
        _header_digest(path, asset["id"], asset.get("work_sha") or asset["sha"],
                       (stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns))
    check(ranges, verified=True)
