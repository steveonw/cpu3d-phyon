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


def _cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def _direction(v, field):
    length = math.hypot(*v)
    if not length or not math.isfinite(length):
        raise ValueError(f"camera.{field}: expected a finite nonzero direction")
    return tuple(x/length for x in v)


def orthographic(camera):
    return isinstance(camera, dict) and (camera.get("projection") == "orthographic"
                                         or "ortho_height" in camera)


def camera_frame(data):
    """Return a filled camera, explicit eye and basis (or None), near and far."""
    if data is None:
        data = {}
    if not isinstance(data, dict):
        raise ValueError("camera: expected an object")
    out = dict(data)
    if "pos" in data:
        if "position" in data:
            raise ValueError("camera: choose position or pos")
        out["position"] = out.pop("pos")
    orbit = ("yaw", "pitch", "distance")
    basis = None
    if "position" in out:
        if any(k in out for k in orbit):
            raise ValueError("camera.position conflicts with yaw, pitch or distance")
        eye = out["position"] = _vec3(out["position"], "camera.position")
        target = out["target"] = _vec3(out.get("target", [0, 0, 0]), "camera.target")
        up = out["up"] = _vec3(out.get("up", [0, 1, 0]), "camera.up")
        delta = tuple(float(a)-float(b) for a, b in zip(eye, target))
        back = _direction(delta, "position - target")
        # Keep even a very small horizontal component (the kit's top view).
        # Exactly parallel up vectors do not determine a roll angle.
        if not any(_cross(up, delta)):
            raise ValueError("camera.up must be nonzero and not parallel to the view")
        right = _direction(_cross(up, back), "up")
        basis = (*eye, *right, *_cross(back, right), *back)
        near, far = .1, 200.
    else:
        if "up" in data:
            raise ValueError("camera.up requires position")
        for name in orbit:
            out[name] = number(data[name], f"camera.{name}") if name in data else DEFAULT_CAMERA[name]
        out["pitch"] = max(-89, min(89, out["pitch"]))
        out["distance"] = max(.1, out["distance"])
        out["target"] = _vec3(data.get("target", DEFAULT_CAMERA["target"]), "camera.target")
        near, far = max(.01, out["distance"]/500), max(200., float(out["distance"])*20)

    if out.get("projection", "perspective") not in ("orthographic", "perspective"):
        raise ValueError("camera.projection must be perspective or orthographic")
    ortho = orthographic(out)
    if ortho:
        if "fov" in out or out.get("projection") == "perspective":
            raise ValueError("camera.ortho_height conflicts with perspective or fov")
        out["projection"] = "orthographic"
        number(out.get("ortho_height"), "camera.ortho_height", 1e-12, 1e12)
    fov = number(out.get("fov", 55), "camera.fov")
    if not 0 < fov < 180:
        raise ValueError("camera.fov must be a usable vertical angle between 0 and 180 degrees")
    # Inverse camera depths are stored in float32.
    near = number(out.get("near", near), "camera.near", 1/MAX_FLOAT32)
    far = number(out.get("far", far), "camera.far", 0, MAX_FLOAT32)
    if near >= far:
        raise ValueError("camera.near must be less than camera.far")
    # Ensure the subpixel scale is finite even at the nearest depth and
    # largest supported preview height.
    tangent = math.tan(math.radians(fov/2))
    if not tangent or not math.isfinite(8192*8/tangent/near):
        raise ValueError("camera.fov is too small for the near plane")
    if basis is not None:
        out.update(near=near, far=far)
        if not ortho:
            out["fov"] = fov
    return out, basis, near, far


def camera(data):
    """Validate a camera without adding orbit keys to a position camera."""
    return camera_frame(data)[0]


def atmosphere(data):
    """Normalize a participating medium using the upstream scene ranges."""
    if data is None:
        return None
    if not isinstance(data, dict):
        raise ValueError("environment.atmosphere: expected an object or null")
    out = {}
    for key, default in (("color", "#20586a"), ("rayColor", "#bfefff")):
        out[key] = color(data.get(key, default), "environment.atmosphere."+key)
    for key, default, low, high in (("density", .35, 0, 20), ("rays", 1, 0, 4),
                                    ("scale", 3, .01, 1e4), ("speed", .3, -100, 100),
                                    ("far", 60, .1, 1e5)):
        out[key] = number(data.get(key, default), "environment.atmosphere."+key, low, high)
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
    if "atmosphere" in data:
        out["atmosphere"] = atmosphere(data["atmosphere"])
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


PATTERNS = ("wood", "marble", "leather", "carbon", "fabric", "brushed", "checker",
            "stripes", "knurl", "concrete", "brick")


def _pattern(spec, path):
    if not isinstance(spec, dict) or spec.get("type") not in PATTERNS:
        raise ValueError(f"{path}.type: expected a supported procedural pattern")
    check_fields(spec, path, ("type", "colors", "scale", "bump"))
    colors = spec.get("colors")
    if not isinstance(colors, list) or not 2 <= len(colors) <= 3:
        raise ValueError(f"{path}.colors: expected two or three colors")
    for i, value in enumerate(colors):
        color(value, f"{path}.colors[{i}]")
    number(spec.get("scale", 1), path+".scale", .0001, 1000)
    number(spec.get("bump", 0), path+".bump", 0, 2)


def material(data, path):
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected an object")
    src = data.get("texture")
    if src is not None and not isinstance(src, str):
        raise ValueError(f"{path}.texture: expected a project-relative PNG path")
    if data.get("mapping") not in (None, "planar", "box", "cylinder", "sphere"):
        raise ValueError(f"{path}.mapping: expected planar, box, cylinder or sphere")
    repeat = data.get("repeat")
    if repeat is not None:
        if isinstance(repeat, (tuple, list)):
            if len(repeat) != 2:
                raise ValueError(f"{path}.repeat: expected a number or [u, v]")
            for i, value in enumerate(repeat):
                number(value, f"{path}.repeat[{i}]", .01, 1000)
        else:
            number(repeat, f"{path}.repeat", .01, 1000)
    if data.get("pattern") is not None:
        _pattern(data["pattern"], path+".pattern")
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


def _profile_size(profile, path="shape"):
    if not isinstance(profile, dict):
        _points(profile, path, 3)
        if any(p == profile[i-1] for i, p in enumerate(profile)):
            raise ValueError(f"{path}: cannot triangulate repeated corners")
        return len(profile)
    kind = profile.get("type")
    if kind in ("rect", "roundedRect"):
        extra = ("radius", "smooth", "segments") if kind == "roundedRect" else ()
        check_fields(profile, path, ("type", "width", "height", *extra))
        for field in ("width", "height"):
            number(profile.get(field, 1), path+"."+field, 1e-4, 1e6)
        if kind == "rect":
            return 4
        number(profile.get("radius", .1), path+".radius", 0, 1e6)
        boolean(profile.get("smooth", False), path+".smooth")
        segments = profile.get("segments", 6)
        if type(segments) is not int or not 1 <= segments <= 64:
            raise ValueError(f"{path}.segments: expected an integer in [1, 64]")
        return 4*(segments+1)
    if kind not in ("circle", "star", "polygon"):
        raise ValueError(f"{path}.type: expected circle, polygon, star, rect, roundedRect or points")
    star = kind == "star"
    fields = ("outer", "inner") if star else ("radius",)
    name, default = ("sides", 6) if kind == "polygon" else ("points", 5 if star else 32)
    check_fields(profile, path, ("type", name, *fields))
    for field in fields:
        number(profile.get(field, 1), path+"."+field, 1e-4, 1e6)
    points = profile.get(name, default)
    if type(points) is not int or not (2 if star else 3) <= points <= 512:
        raise ValueError(f"{path}.{name}: invalid point count")
    return points * (2 if star else 1)


def closed_path(shape):
    path = shape["path"]
    implicit = isinstance(path, dict) and path["type"] in ("circle", "torusKnot")
    return boolean(shape.get("closed", implicit), "closed")


def _path_size(path):
    if isinstance(path, (list, tuple)) and 2 <= len(path) <= MAX_POINTS:
        points = path
        count = len(path)
    elif isinstance(path, dict):
        kind = path.get("type")
        params = {"line": (1, 1, 2048, ("from", "to")),
                  "circle": (64, 3, 2048, ("radius",)),
                  "helix": (200, 2, 4096, ("radius", "height", "turns")),
                  "torusKnot": (256, 8, 4096, ("size", "p", "q"))}
        if not isinstance(kind, str) or kind not in params:
            raise ValueError("path.type: expected line, circle, helix or torusKnot")
        default, low, high, fields = params[kind]
        check_fields(path, "path", ("type", "steps", *fields))
        steps = path.get("steps", default)
        if type(steps) is not int or not low <= steps <= high:
            raise ValueError(f"path.steps: expected an integer in [{low}, {high}]")
        if kind == "torusKnot":
            number(path.get("size", 1), "path.size", 1e-4, 1e6)
            for field in ("p", "q"):
                value = path.get(field, 2)
                if type(value) is not int or not 1 <= value <= 50:
                    raise ValueError(f"path.{field}: expected an integer in [1, 50]")
            return steps
        if kind in ("circle", "helix"):
            number(path.get("radius", 1), "path.radius", 1e-4, 1e6)
            if kind == "circle":
                return steps
            number(path.get("height", 2), "path.height", -1e6, 1e6)
            number(path.get("turns", 3), "path.turns", .01, 1000)
            return steps+1
        points = [path.get("from", [0, 0, 0]), path.get("to", [0, 1, 0])]
        count = steps+1
    else:
        raise ValueError(f"path: expected a path recipe or 2 to {MAX_POINTS} points")
    for i, point in enumerate(points):
        xyz = _vec3(point, f"path[{i}]")
        if max(map(abs, xyz)) > MAX_FLOAT32:
            raise ValueError(f"path[{i}]: coordinates must fit float32")
        if i and xyz == list(points[i-1]):
            raise ValueError(f"path[{i}]: repeated consecutive point")
    return count


def _sweep_size(data):
    tube = data["type"] == "tube"
    fields = ("radius", "sides") if tube else ("shape",)
    check_fields(data, data["type"], ("type", "noise", "path", "closed", "caps", "twist", "scaleEnd", *fields))
    count = _path_size(data.get("path"))
    closed = closed_path(data)
    if closed and count < 3:
        raise ValueError("path: closed paths require at least three points")
    caps = boolean(data.get("caps", not closed), "caps")
    number(data.get("twist", 0), "twist", -36000, 36000)
    number(data.get("scaleEnd", 1), "scaleEnd", 0, 1000)
    profile = data.get("shape")
    if tube:
        number(data.get("radius", .1), "radius", 1e-4, 1e6)
        width = data.get("sides", 12)
        if type(width) is not int or not 3 <= width <= 512:
            raise ValueError("sides: expected an integer in [3, 512]")
    else:
        width = _profile_size(profile)
    triangles = 2 * width * (count-1 + int(closed) + int(caps))
    if triangles > MAX_TRIANGLES:
        raise ValueError(f"sweep: {triangles} triangles exceed the expansion limit")
    return count*width + (2*(width+1) if caps else 0), triangles


def _integer(value, name, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{name}: expected an integer in [{low}, {high}]")
    return value


def _scatter_size(data, depth):
    check_fields(data, "scatter", ("type", "noise", "shape", "count", "width", "depth",
                                   "seed", "scale", "yaw", "tilt", "clump", "round", "height"))
    if depth >= 3:
        raise ValueError("scatter: at most three nested levels")
    count = _integer(data.get("count", 100), "count", 1, 200_000)
    _integer(data.get("seed", 1), "seed", 0, 1_000_000_000)
    for axis in ("width", "depth"):
        number(data.get(axis, 10), axis, 1e-4, 1e5)
    for name in ("scale", "height"):
        value = data.get(name, 1)
        if isinstance(value, list):
            if len(value) != 2:
                raise ValueError(f"{name}: expected two endpoints")
            for i, val in enumerate(value):
                number(val, f"{name}[{i}]", -MAX_FLOAT32, MAX_FLOAT32)
        elif name == "height":
            number(value, name, 0, 1e5)
        else:
            number(value, name, -MAX_FLOAT32, MAX_FLOAT32)
    boolean(data.get("yaw", True), "yaw")
    boolean(data.get("round", False), "round")
    number(data.get("tilt", 0), "tilt", 0, 90)
    number(data.get("clump", 0), "clump", 0, 1)
    try:
        nv, nf = _shape_size(data.get("shape"), depth+1)
    except ValueError as exc:
        raise ValueError(f"shape.{exc}") from exc
    if count*nf > MAX_TRIANGLES or count*nv > 3*MAX_TRIANGLES:
        raise ValueError(f"scatter: {count*nf} triangles and {count*nv} vertices exceed the expansion limit")
    return count*nv, count*nf


def _shape_size(data, depth):
    if not isinstance(data, dict):
        raise ValueError("expected a shape object")
    kind = data.get("type")
    if kind not in ("box", "cylinder", "extrude", "lathe", "plane", "cone", "sphere",
                    "torus", "mesh", "roundedBox", "radial", "sweep", "tube", "terrain", "blade", "scatter"):
        raise ValueError(f"type: unsupported shape type {kind!r}")
    if "holes" in data and kind != "extrude":
        raise ValueError("holes: require an extrusion")
    if "noise" in data:
        n = data["noise"]
        if not isinstance(n, dict):
            raise ValueError("noise: expected an object")
        check_fields(n, "noise", ("amplitude", "scale", "octaves", "seed"))
        number(n.get("amplitude", .02), "noise.amplitude", -10, 10)
        number(n.get("scale", 10), "noise.scale", .001, 1000)
        _integer(n.get("octaves", 3), "noise.octaves", 1, 6)
        _integer(n.get("seed", 1), "noise.seed", 0, 1_000_000)
    if kind == "blade":
        check_fields(data, "blade", ("type", "noise", "width", "height", "segments", "bend", "taper"))
        number(data.get("width", .05), "width", 1e-5, 100)
        number(data.get("height", .6), "height", 1e-4, 1000)
        number(data.get("bend", .15), "bend", -10, 10)
        number(data.get("taper", 1), "taper", 0, 1)
        segments = _integer(data.get("segments", 4), "segments", 1, 32)
        return 2*segments+1, 2*segments-1
    if kind == "scatter":
        return _scatter_size(data, depth)
    if kind == "terrain":
        check_fields(data, "terrain", ("type", "width", "depth", "resolution", "height",
                                       "scale", "seed", "waterLevel", "colorize", "noise"))
        for axis in ("width", "depth"):
            number(data.get(axis, 20), axis, .001, 1e6)
        number(data.get("height", 4), "height", 0, 1e6)
        number(data.get("scale", .08), "scale", 1e-5, 100)
        number(data.get("waterLevel", .35), "waterLevel", 0, 1)
        boolean(data.get("colorize", True), "colorize")
        _integer(data.get("seed", 1), "seed", 0, 1_000_000)
        res = _integer(data.get("resolution", 96), "resolution", 2, 700)
        return (res+1)**2, 2*res*res
    angle = number(data.get("phiLength", 360), "phiLength", 1, 360)
    start = number(data.get("phiStart", 0), "phiStart", -36000, 36000)
    if kind != "lathe" and (angle != 360 or start != 0):
        raise ValueError("phiLength and phiStart require a lathe")
    if kind == "mesh":
        _mesh(data)
        return len(data["positions"]) // 3, len(data["indices"]) // 3
    if kind == "radial":
        return _radial_size(data, depth)
    if kind in ("sweep", "tube"):
        return _sweep_size(data)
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
        n = _profile_size(data.get("shape"))
        holes = data.get("holes", [])
        if not isinstance(holes, list) or len(holes) > 256:
            raise ValueError("holes: expected a list of at most 256 profiles")
        for i, hole in enumerate(holes):
            n += _profile_size(hole, f"holes[{i}]")
            if n + 2*len(holes) > MAX_POINTS:
                raise ValueError(f"holes: bridged cap exceeds {MAX_POINTS} points")
        # Each zero-width bridge adds two corners to each cap, never to the walls.
        return 6*n + 4*len(holes), 4*n + 4*len(holes) - 4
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
        partial = angle < 360
        loop = tuple(profile[0]) == tuple(profile[-1])
        closed = loop or profile[0][0] == profile[-1][0] == 0
        cap = len(profile)-int(loop) if partial and closed else 0
        count = 2 * n * (len(profile)-1) + 2*max(0, cap-2)
        if count > MAX_TRIANGLES:
            raise ValueError(f"profile: {count} triangles exceed the limit of {MAX_TRIANGLES}")
        return (n+int(partial))*len(profile) + 2*cap, count
