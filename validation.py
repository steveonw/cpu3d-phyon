"""Checks shared by direct geometry calls and prepared scene snapshots."""
import math
import re

MAX_FLOAT32 = float.fromhex('0x1.fffffep127')
MAX_POINTS = 20_000
MAX_TRIANGLES = 1_000_000


def number(value, field, low=-math.inf, high=math.inf):
    # JSON booleans are not numbers even though bool subclasses int.
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise ValueError(f"{field}: expected a finite number")
    try:
        finite = math.isfinite(value)
    except OverflowError:
        finite = False
    if not finite:
        raise ValueError(f"{field}: expected a finite number")
    if not low <= value <= high:
        raise ValueError(f"{field}: expected a value in [{low}, {high}]")
    return value


def boolean(value, field):
    if type(value) is not bool:
        raise ValueError(f"{field}: expected true or false")
    return value


# Defaults from alparn/cpu3d 122de8a, src/document.js (createEmptyScene and
# SceneDocument.load). Missing fields get these values. Invalid fields still
# raise ValueError, where upstream would silently substitute the default.
DEFAULT_CAMERA = {"yaw": 35, "pitch": 25, "distance": 9, "target": [0, 0.8, 0]}
DEFAULT_BACKGROUND = {"top": "#171a21", "bottom": "#545a66"}
DEFAULT_FOG = {"near": 16, "far": 45}
DEFAULT_LIGHT = {"direction": [0.55, 0.85, 0.4], "color": "#fff5e6", "intensity": 1, "softness": 0.1}
DEFAULT_EXTRA_LIGHT = {"direction": [0, 1, 0], "color": "#ffffff", "intensity": 0.5}
MAX_EXTRA_LIGHTS = 4


def color(value, field):
    """Return #rrggbb like upstream parseColor: #rgb, #rrggbb or [r, g, b] in 0..1 or 0..255.

    A bare rrggbb without # is also accepted, as before this change.
    """
    if isinstance(value, str):
        text = value.strip().lower()
        if re.fullmatch(r"#[0-9a-f]{3}", text):
            text = "#" + "".join(ch * 2 for ch in text[1:])
        if re.fullmatch(r"#?[0-9a-f]{6}", text):
            return text if text.startswith("#") else "#" + text
    elif isinstance(value, (list, tuple)) and len(value) == 3:
        channels = [number(v, f"{field}[{i}]") for i, v in enumerate(value)]
        k = 1 if any(v > 1 for v in channels) else 255
        # JavaScript Math.round rounds halves up, unlike Python's round.
        return "#" + "".join(f"{max(0, min(255, math.floor(v * k + .5))):02x}" for v in channels)
    raise ValueError(f"{field}: expected a hex color like #ff8800 or [r, g, b]")


def _vec3(value, field):
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        raise ValueError(f"{field}: expected [x, y, z]")
    return [number(v, f"{field}[{i}]") for i, v in enumerate(value)]


def _light(data, base, field, main):
    if not isinstance(data, dict):
        raise ValueError(f"{field}: expected an object")
    out = {
        "direction": _vec3(data["direction"], f"{field}.direction") if "direction" in data
        else list(base["direction"]),
        "color": color(data["color"], f"{field}.color") if "color" in data else base["color"],
        "intensity": number(data["intensity"], f"{field}.intensity", 0, 20) if "intensity" in data
        else base.get("intensity", 1),
    }
    if main:
        out["softness"] = (number(data["softness"], f"{field}.softness", 0, 1)
                           if "softness" in data else base.get("softness", .1))
    return out


def camera(data):
    """Fill a scene camera like upstream: defaults, pitch within +/-89, distance at least 0.1."""
    if data is None:
        data = {}
    if not isinstance(data, dict):
        raise ValueError("camera: expected an object")
    out = dict(data)
    for name in ("yaw", "pitch", "distance"):
        out[name] = number(data[name], f"camera.{name}") if name in data else DEFAULT_CAMERA[name]
    out["pitch"] = max(-89, min(89, out["pitch"]))
    out["distance"] = max(.1, out["distance"])
    out["target"] = (_vec3(data["target"], "camera.target") if "target" in data
                     else list(DEFAULT_CAMERA["target"]))
    return out


def environment(data):
    """Return a filled copy of an environment, matching upstream's defaults."""
    if data is None:
        data = {}
    if not isinstance(data, dict):
        raise ValueError("environment: expected an object")
    out = dict(data)
    background = data.get("background", {})
    if not isinstance(background, dict):
        raise ValueError("environment.background: expected an object")
    out["background"] = dict(background, **{
        side: color(background[side], f"environment.background.{side}") if side in background
        else DEFAULT_BACKGROUND[side] for side in ("top", "bottom")})
    # A missing fog key means upstream's default fog. null or false turns it off.
    out["fog"] = dict(DEFAULT_FOG) if "fog" not in data else data["fog"]
    if out["fog"] is False:
        out["fog"] = None
    out["ground"] = data.get("ground") is not False
    out["light"] = _light(data.get("light", {}), DEFAULT_LIGHT, "environment.light", True)
    lights = data.get("lights", [])
    if not isinstance(lights, list):
        raise ValueError("environment.lights: expected a list")
    # Upstream keeps the first four extra lights and ignores the rest.
    out["lights"] = [_light(l, DEFAULT_EXTRA_LIGHT, f"environment.lights[{i}]", False)
                     for i, l in enumerate(lights[:MAX_EXTRA_LIGHTS])]
    reflections = data.get("reflections", "sky")
    out["reflections"] = reflections if reflections in ("sky", "studio", "none") else "sky"
    fog(out)  # Check the fog distances in the filled copy.
    return out


def fog(environment):
    """Return the scene's distance limits and display color, or None."""
    if not isinstance(environment, dict):
        raise ValueError("environment: expected an object")
    data = environment.get("fog")
    if data is None or data is False:
        return None
    if not isinstance(data, dict):
        raise ValueError("environment.fog: expected near and far distances, null or false")
    near = number(data.get("near"), "environment.fog.near", 0, 1e5)
    far = number(data.get("far"), "environment.fog.far", 0, 1e5)
    background = environment.get("background", {})
    if not isinstance(background, dict):
        raise ValueError("environment.background: expected an object")
    color = background.get("bottom", "#545a66")
    if not isinstance(color, str) or not re.fullmatch(r"#?[0-9a-fA-F]{6}", color):
        raise ValueError("environment.background.bottom: expected six hex digits")
    return near, far, color


def check_fields(data, path, allowed):
    """Report the first unsupported channel, including its object or key path."""
    for field in data:
        if field not in allowed:
            raise ValueError(f"{path}.{field}: unsupported field")


def material(data, path):
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected an object")
    if data.get("pattern") is not None:
        raise ValueError(f"{path}.pattern: procedural patterns are unsupported")
    if "color" in data:
        color(data["color"], f"{path}.color")
    for name, lo, hi in (("specular", 0, 2), ("shininess", 1, 256),
                         ("emissive", 0, 10), ("metalness", 0, 1), ("roughness", 0, 1)):
        if name in data and not (name == "roughness" and data[name] is None):
            number(data[name], f"{path}.{name}", lo, hi)
    for name in ("flat", "doubleSided", "castShadow"):
        if name in data:
            boolean(data[name], f"{path}.{name}")


def _points(points, field, minimum, *, radial=False):
    if not isinstance(points, (list, tuple)) or not minimum <= len(points) <= MAX_POINTS:
        raise ValueError(f"{field}: expected {minimum} to {MAX_POINTS} points")
    for i, point in enumerate(points):
        if not isinstance(point, (list, tuple)) or len(point) != 2:
            raise ValueError(f"{field}[{i}]: expected two coordinates")
        number(point[0], f"{field}[{i}][0]", 0 if radial else -MAX_FLOAT32, MAX_FLOAT32)
        number(point[1], f"{field}[{i}][1]", -MAX_FLOAT32, MAX_FLOAT32)


def _mesh(data):
    positions = data.get("positions")
    indices = data.get("indices")
    if not isinstance(positions, list) or not positions or len(positions) % 3:
        raise ValueError("positions: expected a nonempty flat list of xyz triples")
    if not isinstance(indices, list) or not indices or len(indices) % 3:
        raise ValueError("indices: expected a nonempty flat list of triangle triples")
    if len(indices) > MAX_TRIANGLES * 3:
        raise ValueError(f"indices: triangle count exceeds the limit of {MAX_TRIANGLES}")
    count = len(positions) // 3
    # A fully unwelded mesh can have three vertices per allowed triangle.
    if count > 3 * MAX_TRIANGLES:
        raise ValueError(f"positions: vertex count exceeds the limit of {3 * MAX_TRIANGLES}")
    for i, x in enumerate(positions):
        number(x, f"positions[{i}]", -MAX_FLOAT32, MAX_FLOAT32)
    if "colors" in data:
        colors = data["colors"]
        if not isinstance(colors, list) or len(colors) != len(positions):
            raise ValueError("colors: expected one flat RGB triple per vertex")
        for i, x in enumerate(colors):
            number(x, f"colors[{i}]", 0, 1)
    for i, index in enumerate(indices):
        if type(index) is not int or not 0 <= index < count:
            raise ValueError(f"indices[{i}]: expected an integer in [0, {count-1}]")


def shape(data):
    """Preflight the entire recipe before building any copies or allocating arrays."""
    _shape_size(data, 0)


def _radial_size(data, depth):
    if depth >= 3:
        raise ValueError("radial: at most three nested levels")
    count = data.get("count", 8)
    if type(count) is not int or not 1 <= count <= 2048:
        raise ValueError("count: expected an integer in [1, 2048]")
    if data.get("axis", "y") not in ("x", "y", "z"):
        raise ValueError("axis: expected x, y or z")
    number(data.get("radius", 0), "radius", -1e4, 1e4)
    for name in ("angle", "startAngle"):
        number(data.get(name, 0), name, -36000, 36000)
    for name in ("offset", "rotation"):
        if name in data:
            _vec3(data[name], name)
    try:
        vertices, triangles = _shape_size(data.get("shape"), depth+1)
    except ValueError as exc:
        raise ValueError(f"shape.{exc}") from exc
    if triangles * count > MAX_TRIANGLES or vertices * count > 3 * MAX_TRIANGLES:
        raise ValueError(f"radial: {triangles*count} triangles and {vertices*count} vertices "
                         "exceed the expansion limit")
    return vertices * count, triangles * count


def _shape_size(data, depth):
    if not isinstance(data, dict):
        raise ValueError("expected a shape object")
    kind = data.get("type")
    if kind not in ("box", "cylinder", "extrude", "lathe", "plane", "cone", "sphere",
                    "torus", "mesh", "roundedBox", "radial"):
        raise ValueError(f"type: unsupported shape type {kind!r}")
    if (data.get("holes") or data.get("noise") or
            number(data.get("phiLength", 360), "phiLength") != 360 or
            number(data.get("phiStart", 0), "phiStart") != 0):
        raise ValueError("holes, displacement and partial revolutions are unsupported")
    if kind == "mesh":
        _mesh(data)
        return len(data["positions"]) // 3, len(data["indices"]) // 3
    if kind == "radial":
        return _radial_size(data, depth)
    if kind == "roundedBox":
        for name in ("width", "height", "depth"):
            number(data.get(name, 1), name, 1e-4, 1e6)
        for name in ("radius", "cornerRadius"):
            number(data.get(name, .05), name, 0, 1e6)
        boolean(data.get("smooth", False), "smooth")
        n = data.get("segments", 6)
        if type(n) is not int or not 1 <= n <= 32:
            raise ValueError("segments: expected an integer in [1, 32]")
        width = 4 * (n+1)
        return (2*n+4)*width+2, 4*(n+1)*width
    dimensions = {"box": ("width", "height", "depth"), "cylinder": ("height",),
                  "cone": ("radius", "height"), "plane": ("width", "depth"),
                  "sphere": ("radius",), "torus": ("radius", "tube"),
                  "extrude": ("depth",), "lathe": ()}
    for field in dimensions[kind]:
        if field in data:
            number(data[field], field, 1e-4, 1e6)
    if kind in ("box", "plane"):
        return (24, 12) if kind == "box" else (4, 2)
    if kind == "extrude":
        profile = data.get("shape")
        if isinstance(profile, dict):
            if profile.get("type") != "roundedRect":
                raise ValueError("shape.type: expected roundedRect or a list of points")
            for field in ("width", "height"):
                number(profile.get(field, 1), "shape."+field, 1e-4, 1e6)
            number(profile.get("radius", .1), "shape.radius", 0, 1e6)
            boolean(profile.get("smooth", False), "shape.smooth")
            segments = profile.get("segments", 6)
            if type(segments) is not int or not 1 <= segments <= 64:
                raise ValueError("shape.segments: expected an integer in [1, 64]")
            n = 4*(segments+1)
        else:
            _points(profile, "shape", 3)
            n = len(profile)
        # Conservative cap bound before any radial expansion. Coincident
        # arc endpoints can reduce the final count without removing walls.
        return 6*n, 4*n-4
    n = data.get("segments", 48 if kind in ("lathe", "torus") else 32)
    if type(n) is not int or not 3 <= n <= 512:
        raise ValueError("segments: expected an integer in [3, 512]")
    if kind in ("sphere", "torus"):
        field, minimum = ("rings", 2) if kind == "sphere" else ("sides", 3)
        count = data.get(field, 16)
        if type(count) is not int or not minimum <= count <= 512:
            raise ValueError(f"{field}: expected an integer in [{minimum}, 512]")
        return n*(count + int(kind == "sphere")), 2*n*count
    if kind == "cone":
        return 3*n+1, 3*n
    if kind == "cylinder":
        for name in ("radiusTop", "radiusBottom"):
            number(data.get(name, .5), name, 0, 1e6)
        caps = boolean(data.get("caps", True), "caps")
        ends = sum(data.get(k, .5) > 0 for k in ("radiusTop", "radiusBottom")) if caps else 0
        return 2*n + ends*(n+1), (2+ends)*n
    else:
        profile = data.get("profile")
        _points(profile, "profile", 2, radial=True)
        count = 2 * n * (len(profile)-1)
        if count > MAX_TRIANGLES:
            raise ValueError(f"profile: {count} triangles exceed the limit of {MAX_TRIANGLES}")
        return n*len(profile), count
