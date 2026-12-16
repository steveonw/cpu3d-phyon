"""Fixed camera-plane stress scenes. Units are world units, angles are degrees."""

SIZE = 129, 87


def box(key, size, position, rotation=(0, 0, 0), *, flat=False):
    w, h, d = size
    return dict(id=key, scale=[1, 1, 1], rotation=rotation, position=position, visible=True,
                shape=dict(type="box", width=w, height=h, depth=d),
                material=dict(color="#33a5e0" if key == "near" else "#f49442",
                              specular=.35, shininess=16, flat=flat))


def document(objects, distance=4, target=(0, 0, 0)):
    return dict(camera=dict(yaw=0, pitch=0, distance=distance, target=target),
                environment=dict(ground=False, fog=None, background=dict(top="#171a21", bottom="#545a66"),
                                 light=dict(direction=[.35, .45, .9], color="#ffffff", intensity=1)),
                objects=objects)


def cases():
    near = box("near", [.017, .013, .008], [0, 0, 3.986], [12, 34, -9])
    wall = box("wall", [2, 1.6, .4], [.6, .25, 0], [10, -20, 3], flat=True)
    far = box("far", [210, 130, 38], [0, 0, -210], [-11, 27, 8])
    result = {}
    for i, offset in enumerate((.013, .005, .002, 0, -.002, -.004, -.007, -.012, -.03, 0)):
        result[f"approach-{i}"] = document([wall, near], target=(0, 0, offset))
    result["flat"] = document([dict(near, material=dict(near["material"], flat=True))])
    result["far"] = document([far])
    result["both"] = document([far, near, wall])
    result["distance-scaled"] = document([dict(far, position=[0, 0, -390])], distance=20)
    result["guard"] = document([box("near", [160, 140, .2], [1, 0, 0], [2, 1, -3])])
    result["behind"] = document([dict(near, position=[0, 0, 5])])
    result["beyond"] = document([dict(far, position=[0, 0, -400])])
    return result


def close_cameras():
    distances = [6, 4.5, 3.92, 3.57, 3.41, 3, 2.45, 1.92, 1.55, .6]
    return [dict(yaw=0, pitch=6, distance=d, target=[.17, .45, 0]) for d in distances]
