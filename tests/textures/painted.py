"""Rebuild the 08C projection fixture, including asymmetric, pixel-aligned test charts."""
import json
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]/"examples"
INK, TEAL, ICE, WHITE, RED, SUN = "#102440", "#0a868d", "#64f5ef", "#ffedcb", "#eb5230", "#ffb72f"


def charts():
    # The top and bottom and each seam deliberately have different neighbors.
    panel = Image.new("RGB", (512, 256), INK)
    pen = ImageDraw.Draw(panel)
    for j in range(0, 256, 8):
        pen.line((0, j, 512, j), "#1b3450", 2)
    for x in (148, 364):
        pen.rounded_rectangle((x-21, 68, x+21, 155), 21, ICE)
        pen.ellipse((x-12, 78, x+4, 94), "#ffffff")
        for k in (-1, 0, 1):
            pen.line((x+k*15-3, 179, x+k*15+3, 165), RED, 6)
    pen.arc((220, 128, 292, 187), 12, 168, ICE, 8)
    pen.rounded_rectangle((41, 41, 85, 49), 4, SUN)
    pen.rounded_rectangle((93, 41, 109, 49), 4, WHITE)
    panel.save(ROOT/"textures/pilot.png")

    band = Image.new("RGB", (512, 256), WHITE)
    pen = ImageDraw.Draw(band)
    for lo, hi, color in ((0, 12, INK), (13, 25, TEAL), (47, 186, RED), (187, 199, SUN),
                           (220, 223, INK), (224, 255, TEAL)):
        pen.rectangle((0, lo, 511, hi), color)
    for u in range(0, 512, 16):
        pen.line((u, 54, u, 68 if u % 64 == 0 else 60), WHITE, 2)
    for u in (0, 128, 384, 512):
        for offset in (-16, 0, 16):
            x = u+offset
            pen.polygon([(x-6, 98), (x+2, 98), (x+14, 123), (x+2, 148),
                         (x-6, 148), (x+6, 123)], WHITE)
    pen.ellipse((204, 69, 308, 173), INK, WHITE, 5)
    pen.polygon([(256, 80), (264, 112), (291, 121), (264, 130),
                 (256, 161), (248, 130), (221, 121), (248, 112)], ICE)
    band.save(ROOT/"textures/dial.png")

    tile = Image.new("RGB", (128, 128), TEAL)
    pen = ImageDraw.Draw(tile)
    for v in range(0, 128, 32):
        for u in range(0, 128, 32):
            pen.rectangle((u+1, v+1, u+31, v+31), "#147880")
            pen.line((u+6, v+20, u+16, v+10, u+26, v+20), "#36b8af", 4)
    pen.rectangle((0, 118, 127, 127), SUN)
    tile.save(ROOT/"textures/chevrons.png")


def scene():
    parts = []
    def add(key, shape, pos, color=WHITE, *, mapping=None, src="dial", repeat=1,
            rot=(0, 0, 0), scale=(1, 1, 1), emit=0):
        mat = dict(color=color, specular=.19, shininess=52, emissive=emit)
        if mapping:
            mat.update(texture=f"textures/{src}.png", mapping=mapping, repeat=repeat)
        parts.append(dict(id=key, shape=shape, position=pos, rotation=rot, scale=scale, material=mat))
    def box(w, h, d, r):
        return dict(type="roundedBox", width=w, height=h, depth=d, radius=r, segments=6)
    def cylinder(r, h):
        return dict(type="cylinder", radiusTop=r, radiusBottom=r, height=h, segments=64)
    def ball(r):
        return dict(type="sphere", radius=r, segments=48, rings=24)
    add("stage", cylinder(2.19, .15), [0, -.095, 0], INK)
    add("rim", cylinder(2.16, .044), [0, -.06, 0], ICE, emit=.5)
    add("deck", cylinder(2.13, .03), [0, -.015, 0], "#35617c")
    add("pack", box(1.69, 1.43, .77, .19), [0, 1.55, -.58], RED)
    add("chest", cylinder(.79, 1.17), [0, 1.53, 0], "#ffffff", mapping="cylinder")
    add("neck", cylinder(.52, .25), [0, 2.17, 0], INK)
    add("helmet", box(2.27, 1.44, 1.49, .36), [0, 2.98, 0])
    add("bezel", box(2.06, 1.16, .33, .16), [0, 2.96, .624], "#18445a")
    face = dict(type="extrude", depth=.055,
                shape=dict(type="roundedRect", width=1.87, height=.962, radius=.2, segments=12))
    add("face", face, [0, 2.96, .792], "#ffffff", mapping="planar", src="pilot", emit=.64)
    add("stem", cylinder(.042, .42), [.59, 3.88, 0], INK)
    add("signal", ball(.165), [.59, 4.12, 0], RED, emit=.27)
    for side, sign in (("left", -1), ("right", 1)):
        add(side+"-ear", cylinder(.42, .18), [1.17*sign, 2.98, 0], RED, rot=[0, 0, 90])
        add(side+"-headset", cylinder(.25, .2), [1.19*sign, 2.98, 0], INK, rot=[0, 0, 90])
        add(side+"-lamp", cylinder(.13, .21), [1.2*sign, 2.98, 0], ICE, rot=[0, 0, 90], emit=.51)
        add(side+"-joint", cylinder(.213, .6), [.96*sign, 1.85, 0], INK, rot=[0, 0, 90])
        add(side+"-arm", cylinder(.245, .75), [1.26*sign, 1.43, .04], INK, rot=[0, 0, 12*sign])
        add(side+"-pad", ball(.414), [1.18*sign, 1.87, 0], "#ffffff", mapping="sphere",
            repeat=[2, 1], scale=[1, 1.08, .92], rot=[8, 30*sign, 16*sign])
        add(side+"-hand", ball(.32), [1.36*sign, 1.03, .08], RED, scale=[1, 1.14, 1])
        add(side+"-thumb", ball(.145), [1.17*sign, 1.09, .303], WHITE)
        add(side+"-shin", cylinder(.266, .7), [.46*sign, .69, 0], "#2c4656")
        add(side+"-sole", box(.82, .19, 1.08, .09), [.48*sign, .112, .12], INK)
        add(side+"-boot", box(.825, .48, 1.08, .155), [.48*sign, .4, .12], "#ffffff",
            mapping="box", src="chevrons", repeat=1.5, rot=[0, sign*7, 0])
    env = dict(ground=False, fog=None, background=dict(top="#091d37", bottom="#4c7a95"),
               light=dict(direction=[-.5, .84, .68], color="#ffebdc", intensity=1.07),
               lights=[dict(direction=[.85, .4, -.66], color="#a9edff", intensity=1.44),
                       dict(direction=[.76, .25, .85], color="#dcf9ff", intensity=.38)])
    return dict(format="cpu3d-scene", version=1,
                camera=dict(yaw=22, pitch=10, distance=7.55, target=[0, 1.99, 0], fov=39),
                environment=env, objects=parts)


if __name__ == "__main__":
    charts()
    (ROOT/"painted.json").write_text(json.dumps(scene(), indent=2)+"\n")
