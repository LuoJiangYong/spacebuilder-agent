"""Single-room camera pose and timing rules, shared with background Blender."""
import math


def lerp(a, b, t):
    return [x + (y - x) * t for x, y in zip(a, b)]


def pose(stops, frame):
    for a, b in zip(stops, stops[1:]):
        if a['frame'] <= frame <= b['frame']:
            if frame == a['frame']:
                return a
            if frame == b['frame']:
                return b
            t = (frame - a['frame']) / (b['frame'] - a['frame'])
            t = t * t * (3 - 2 * t)
            return dict(frame=frame, eye=lerp(a['eye'], b['eye'], t),
                        target=lerp(a['target'], b['target'], t),
                        lens_mm=a['lens_mm'] + t * (b['lens_mm'] - a['lens_mm']))
    raise ValueError('帧号不在机位路线内')


def minimum_aim(a, b):
    # The horizontal look vector moves on a line, even with the eased timing.
    # Find its continuous minimum length, excluding a look reversal or pole.
    start, end = [[x - y for x, y in zip(p['target'][:2], p['eye'][:2])] for p in (a, b)]
    delta = [x - y for x, y in zip(end, start)]
    square = sum(x*x for x in delta)
    t = max(0, min(1, -sum(x*y for x, y in zip(start, delta)) / square)) if square else 0
    return math.hypot(*lerp(start, end, t))


def sample_frames(frames):
    return [1, (1 + frames)//2, frames]
