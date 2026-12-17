"""Sparse, absolute-time channels matching alparn/cpu3d's v1 animation keys."""
from bisect import bisect_left
from dataclasses import dataclass
import math

if __package__:
    from . import validation
else:
    import validation


_LIMITS = {"yaw": (-1e5, 1e5), "pitch": (-89, 89), "distance": (.1, 1e4),
           "emissive": (0, 10)}
_CAMERA = ("yaw", "pitch", "distance", "target")
_OBJECT = ("position", "rotation", "scale", "emissive")
_WAVE = ("axis", "amplitude", "period", "phase")
_MOTION_FIELDS = {
    "spin": ("axis", "speed", "step", "pivot"),
    "swing": (*_WAVE, "pivot"),
    "bob": _WAVE,
    "wind": ("strength", "wavelength", "speed", "direction"),
    "flow": ("axis", "distance", "speed", "phase", "fade"),
    "orbit": ("axis", "center", "speed"),
    "pulse": ("min", "max", "period", "phase", "blink"),
}


def _value(channel, value, field):
    if channel in _LIMITS:
        return validation.number(value, field, *_LIMITS[channel])
    if channel == "scale" and isinstance(value, (int, float)):
        value = [value]*3
    return tuple(float(v) for v in validation._vec3(value, field))


def _sample(times, values, t, ease):
    if t <= times[0]:
        return values[0]
    if t >= times[-1]:
        return values[-1]
    # The upstream step rule holds the left value at an interior key.
    i = bisect_left(times, t)-1
    if ease == "step":
        return values[i]
    dt = times[i+1]-times[i]
    u = (t-times[i])/dt
    a, b = values[i:i+2]
    if ease == "spline":
        left, right = max(i-1, 0), min(i+2, len(times)-1)
        p, n = values[left], values[right]
        u2, u3 = u*u, u*u*u
        h00, h10, h01, h11 = 2*u3-3*u2+1, u3-2*u2+u, -2*u3+3*u2, u3-u2

        def one(x, y, prev, following):
            slope = (h10*(y-prev)/(times[i+1]-times[left])
                     + h11*(following-x)/(times[right]-times[i]))
            return h00*x + h01*y + slope*dt

        if isinstance(a, tuple):
            return tuple(map(one, a, b, p, n))
        return one(a, b, p, n)
    if ease == "smooth":
        u = u*u*(3-2*u)
    if isinstance(a, tuple):
        return tuple(x + (y-x)*u for x, y in zip(a, b))
    return a + (b-a)*u


@dataclass(frozen=True)
class Track:
    ease: str
    channels: tuple

    def at(self, time):
        result = {}
        for name, times, values in self.channels:
            value = _sample(times, values, time, self.ease)
            if not all(math.isfinite(x) for x in (value if isinstance(value, tuple) else (value,))):
                raise ValueError(f"Nonfinite sampled {name}")
            result[name] = value
        return result


def compile_track(spec, path, *, camera=False):
    """Normalize keys to milliseconds once. Later keys replace only repeated channels."""
    if spec is None:
        return None
    if not isinstance(spec, dict):
        raise ValueError(f"{path}: expected an object")
    # Check even when there are no keys. Unsupported tracks must never
    # silently drop out of motion_slots.
    validation.check_fields(spec, path, ("keys", "ease") if camera else
                            ("keys", "ease", *_MOTION_FIELDS))
    if not camera:
        for name, fields in _MOTION_FIELDS.items():
            if isinstance(spec.get(name), dict):
                validation.check_fields(spec[name], path+"."+name, fields)
    keys = spec.get("keys")
    if not camera and keys is None:
        return None
    if not isinstance(keys, list) or len(keys) > 256:
        raise ValueError(f"{path}.keys: expected a list of at most 256 keys")
    if not keys:
        return None
    ease = spec.get("ease", "spline" if camera else "smooth")
    if ease not in ("smooth", "step", "linear", "spline"):
        raise ValueError(f"{path}.ease: expected smooth, step, linear or spline")
    allowed = _CAMERA if camera else _OBJECT
    channels = {name: {} for name in allowed}
    for i, key in enumerate(keys):
        field = f"{path}.keys[{i}]"
        if not isinstance(key, dict) or not any(name in key for name in allowed):
            raise ValueError(f"{field}: expected a key with a supported channel")
        validation.check_fields(key, field, ("t", *allowed))
        t = validation.number(key.get("t"), field+".t", 0, 3600)
        t = math.floor(t*1000 + .5)/1000
        for name in allowed:
            if name in key:
                channels[name][t] = _value(name, key[name], field+"."+name)
    packed = []
    for name, values in channels.items():
        if values:
            times = tuple(sorted(values))
            packed.append((name, times, tuple(values[t] for t in times)))
    return Track(ease, tuple(packed))
