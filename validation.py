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


def material(data, path):
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected an object")
    if "color" in data:
        color = data["color"]
        if not isinstance(color, str) or not re.fullmatch(r"#?[0-9a-fA-F]{6}", color):
            raise ValueError(f"{path}.color: expected six hex digits, for example #cc8844")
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


def shape(data):
    """Validate supported recipes and check the expansion budget before allocation."""
    if not isinstance(data, dict):
        raise ValueError("expected a shape object")
    kind = data.get("type")
    if kind not in ("box", "cylinder", "extrude", "lathe", "plane", "cone"):
        raise ValueError(f"type: unsupported shape type {kind!r}")
    if (data.get("holes") or data.get("noise") or
            number(data.get("phiLength", 360), "phiLength") != 360 or
            number(data.get("phiStart", 0), "phiStart") != 0):
        raise ValueError("holes, displacement and partial revolutions are unsupported")
    dimensions = {"box": ("width", "height", "depth"), "cylinder": ("height",),
                  "cone": ("radius", "height"), "plane": ("width", "depth"),
                  "extrude": ("depth",), "lathe": ()}
    for field in dimensions[kind]:
        if field in data:
            number(data[field], field, 1e-4, 1e6)
    if kind in ("box", "plane"):
        return
    if kind == "extrude":
        _points(data.get("shape"), "shape", 3)
        return
    n = data.get("segments", 48 if kind == "lathe" else 32)
    if type(n) is not int or not 3 <= n <= 512:
        raise ValueError("segments: expected an integer in [3, 512]")
    if kind == "cone":
        return  # Like the reference, a cone always includes its base.
    if kind == "cylinder":
        for name in ("radiusTop", "radiusBottom"):
            number(data.get(name, .5), name, 0, 1e6)
        boolean(data.get("caps", True), "caps")
    else:
        profile = data.get("profile")
        _points(profile, "profile", 2, radial=True)
        count = 2 * n * (len(profile)-1)
        if count > MAX_TRIANGLES:
            raise ValueError(f"profile: {count} triangles exceed the limit of {MAX_TRIANGLES}")
