"""Blender side: objects, materials, lights, camera and rendering."""

import math

import bpy
import numpy as np
from mathutils import Matrix, Vector

from .geometry import rgb

UNIT = 92.5  # pixels per scene unit at final size
CELL = (216, 234)
DISTANCE = 15.0  # camera to the middle of the figure
FOOT = 9.5  # pixels between the foot line and the lower edge: the lowest row of the soles is 225


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("METAL", "OPTIX", "CUDA", "HIP", "ONEAPI"):
        try:
            prefs.compute_device_type = kind
        except TypeError:
            continue
        prefs.get_devices()
        for d in prefs.devices:
            d.use = d.type == kind
        break


def clear():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for store in (bpy.data.meshes, bpy.data.hair_curves, bpy.data.materials, bpy.data.lights, bpy.data.cameras):
        for item in list(store):
            store.remove(item)


def _link(name, data):
    o = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(o)
    return o


def add_mesh(name, verts, quads, material, color=None, matrix=None):
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(verts))
    me.vertices.foreach_set("co", np.asarray(verts, np.float32).ravel())
    me.loops.add(quads.size)
    me.loops.foreach_set("vertex_index", quads.astype(np.int32).ravel())
    me.polygons.add(len(quads))
    me.polygons.foreach_set("loop_start", np.arange(0, quads.size, 4, dtype=np.int32))
    if color is not None:
        a = me.attributes.new("tint", "FLOAT_COLOR", "POINT")
        a.data.foreach_set("color", _rgba(color).ravel())
    me.update(calc_edges=True)
    me.shade_smooth()
    me.materials.append(material)
    o = _link(name, me)
    if matrix is not None:
        o.matrix_world = Matrix(matrix.tolist())
    return o


def add_fur(name, groom, material, radius):
    n, k = groom["points"].shape[:2]
    data = bpy.data.hair_curves.new(name)
    data.add_curves([k] * n)
    data.set_types(type="CATMULL_ROM")
    data.attributes["position"].data.foreach_set("vector", groom["points"].astype(np.float32).ravel())
    t = np.linspace(0, 1, k, dtype=np.float32)
    profile = np.clip(1.0 - t**1.4, 0.10, 1.0)
    r = (groom["thick"][:, None] * profile[None] * radius).astype(np.float32)
    data.attributes.new("radius", "FLOAT", "POINT").data.foreach_set("value", r.ravel())
    data.attributes.new("tint", "FLOAT_COLOR", "CURVE").data.foreach_set("color", _rgba(groom["color"]).ravel())
    data.materials.append(material)
    return _link(name, data)


def _rgba(c):
    return np.concatenate([c, np.ones((len(c), 1), np.float32)], 1).astype(np.float32)


# --- materials --------------------------------------------------------------


class Nodes:
    """Tiny helper that keeps shader graphs readable."""

    def __init__(self, name):
        self.material = bpy.data.materials.new(name)
        self.material.use_nodes = True
        self.tree = self.material.node_tree
        self.tree.nodes.clear()

    def add(self, kind, inputs=None, **props):
        n = self.tree.nodes.new(kind)
        for k, v in props.items():
            setattr(n, k, v)
        for k, v in (inputs or {}).items():
            self.set(n.inputs[k], v)
        return n

    def set(self, socket, value):
        if isinstance(value, bpy.types.NodeSocket):
            self.tree.links.new(value, socket)
        elif isinstance(value, np.ndarray) and socket.type == "RGBA":
            socket.default_value = (*[float(x) for x in value], 1.0)
        elif isinstance(value, np.ndarray):
            socket.default_value = [float(x) for x in value]
        else:
            socket.default_value = value

    def math(self, op, a, b=None, c=None, clamp=False):
        n = self.add("ShaderNodeMath", operation=op, use_clamp=clamp)
        for i, v in enumerate((a, b, c)):
            if v is not None:
                self.set(n.inputs[i], v)
        return n.outputs[0]

    def vmath(self, op, a, b=None, out="Vector"):
        n = self.add("ShaderNodeVectorMath", operation=op)
        self.set(n.inputs[0], a)
        if b is not None:
            self.set(n.inputs[1], b)
        return n.outputs[out]

    def ramp(self, x, low, high):
        n = self.add("ShaderNodeMapRange", {"Value": x, "From Min": low, "From Max": high}, interpolation_type="SMOOTHSTEP")
        return n.outputs[0]

    def blend(self, w, a, b, mode="MIX"):
        n = self.add("ShaderNodeMix", data_type="RGBA", blend_type=mode)
        self.set(n.inputs[0], w)
        self.set(n.inputs[6], a)
        self.set(n.inputs[7], b)
        return n.outputs[2]

    def out(self, shader):
        self.add("ShaderNodeOutputMaterial", {"Surface": shader})
        return self.material


def fur_material(gloss=0.40, sheen=0.5):
    g = Nodes("fur")
    tint = g.add("ShaderNodeAttribute", attribute_name="tint", attribute_type="GEOMETRY").outputs["Color"]
    along = g.add("ShaderNodeHairInfo").outputs["Intercept"]
    shade = g.math("ADD", 0.62, g.math("MULTIPLY", g.ramp(along, 0.0, 0.75), 0.38))
    color = g.blend(1.0, tint, g.add("ShaderNodeCombineColor", {0: shade, 1: shade, 2: shade}).outputs[0], "MULTIPLY")
    hair = g.add(
        "ShaderNodeBsdfHairPrincipled",
        {"Color": color, "Roughness": gloss, "Radial Roughness": sheen, "Coat": 0.0, "IOR": 1.5, "Random Roughness": 0.1},
    )
    return g.out(hair.outputs[0])


def skin_material(name, color=None, rough=0.5, soft=0.0, soft_color=None, specular=0.4, coat=0.0, glow=0.0):
    g = Nodes(name)
    if color is None:
        color = g.add("ShaderNodeAttribute", attribute_name="tint", attribute_type="GEOMETRY").outputs["Color"]
    inputs = {
        "Base Color": color, "Roughness": rough, "Specular IOR Level": specular, "Coat Weight": coat, "Coat Roughness": 0.08,
        "Subsurface Weight": soft, "Subsurface Scale": 0.06, "Emission Color": color, "Emission Strength": glow,
    }
    if soft_color is not None:
        inputs["Subsurface Radius"] = soft_color
    return g.out(g.add("ShaderNodeBsdfPrincipled", inputs).outputs[0])


def eye_material(name, gaze, look, lights):
    """Painted iris with real depth cues. `look` holds the colours and angular sizes."""
    g = Nodes(name)
    d = g.vmath("NORMALIZE", g.add("ShaderNodeTexCoord").outputs["Object"])
    front = np.asarray(gaze, float)
    right = np.cross(front, (0, 0, 1.0))
    right /= np.linalg.norm(right)
    up = np.cross(right, front)
    a, b, c = (g.vmath("DOT_PRODUCT", d, v, "Value") for v in (right, up, front))
    r = g.math("DIVIDE", g.math("ARCCOSINE", c), math.radians(look["iris"]))
    flat = g.math("SQRT", g.math("ADD", g.math("ADD", g.math("MULTIPLY", a, a), g.math("MULTIPLY", b, b)), 1e-6))
    ca, sa = g.math("DIVIDE", a, flat), g.math("DIVIDE", b, flat)

    spokes = g.add("ShaderNodeCombineXYZ", {0: g.math("MULTIPLY", ca, 5.5), 1: g.math("MULTIPLY", sa, 5.5), 2: g.math("MULTIPLY", r, 0.9)})
    fibre = g.add("ShaderNodeTexNoise", {"Vector": spokes.outputs[0], "Scale": 1.6, "Detail": 3.0, "Roughness": 0.6}).outputs[0]
    low = g.ramp(g.math("MULTIPLY", g.math("MULTIPLY", sa, r), -1.0), -0.35, 0.80)
    color = g.blend(low, look["dark"], look["light"])
    color = g.blend(g.math("MULTIPLY", g.ramp(fibre, 0.36, 0.76), 0.34), color, g.blend(low, look["light"], look["spark"]))
    color = g.blend(g.math("MULTIPLY", g.ramp(low, 0.62, 1.0), 0.65), color, look["spark"])
    ring = g.ramp(r, look["pupil"] + 0.16, look["pupil"])
    color = g.blend(g.math("MULTIPLY", ring, 0.55), color, look["dark"])
    color = g.blend(g.ramp(r, 0.74, 0.97), color, look["rim"])
    color = g.blend(g.ramp(r, look["pupil"] + 0.035, look["pupil"] - 0.035), color, look["black"])
    ball = g.blend(g.ramp(r, 1.0, 1.5), look["white"], look["corner"])
    color = g.blend(g.ramp(r, 0.975, 1.06), color, ball)
    shade = g.ramp(g.add("ShaderNodeSeparateXYZ", {0: d}).outputs[2], 0.72, 0.18)
    color = g.blend(g.math("MULTIPLY", g.math("SUBTRACT", 1.0, shade), 0.7), color, look["black"])

    glint = 0.0
    for direction, inner, outer, power in lights:
        near = g.vmath("DOT_PRODUCT", d, np.asarray(direction, float), "Value")
        spot = g.ramp(near, math.cos(math.radians(outer)), math.cos(math.radians(inner)))
        glint = g.math("MAXIMUM", glint, g.math("MULTIPLY", spot, power))
    shader = g.add(
        "ShaderNodeBsdfPrincipled",
        {"Base Color": color, "Roughness": 0.3, "Specular IOR Level": 0.0, "Emission Color": g.blend(glint, color, np.ones(3)),
         "Emission Strength": g.math("ADD", look["glow"], g.math("MULTIPLY", glint, 1.6))},
    )
    return g.out(shader.outputs[0])


# --- light and camera -------------------------------------------------------


def _area(name, at, aim, size, watts, color):
    light = bpy.data.lights.new(name, "AREA")
    light.shape = "DISK"
    light.size, light.energy, light.color = size, watts, color
    o = _link(name, light)
    o.location = at
    o.rotation_euler = (Vector(aim) - Vector(at)).to_track_quat("-Z", "Y").to_euler()
    return o


def film_light(power=1.0):
    """Warm key from upper left, cool fill from the right, two bright rims from behind."""
    aim = (0, 0, 1.1)
    _area("key", (-3.4, -4.6, 4.6), aim, 2.6, 680 * power, (1.0, 0.88, 0.74))
    _area("fill", (4.4, -4.2, 1.2), aim, 4.0, 170 * power, (0.88, 0.92, 1.0))
    _area("rim-left", (-3.6, 3.6, 3.0), aim, 1.8, 220 * power, (1.0, 0.93, 0.82))
    _area("rim-right", (3.4, 3.4, 3.4), aim, 1.8, 700 * power, (0.96, 0.97, 1.0))
    _world((0.62, 0.60, 0.68), 0.45 * power)


def ring_light(power=1.0):
    """Light with no direction in the picture plane, so the ring may be turned."""
    _world((0.9, 0.86, 0.95), 0.28 * power)
    _area("front", (0, -9, 0), (0, 0, 0), 1.0, 1500 * power, (1.0, 0.92, 0.82))
    _area("inside", (0, 1.6, 0), (0, 0, 0), 0.6, 90 * power, (0.95, 0.97, 1.0)).data.shape = "DISK"


def _world(color, strength):
    world = bpy.data.worlds.get("sky") or bpy.data.worlds.new("sky")
    bpy.context.scene.world = world
    world.use_nodes = True
    bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs[0].default_value = (*color, 1)
    bg.inputs[1].default_value = strength


def camera(width, height, center, units_high, distance=DISTANCE, above=0.0):
    """Long lens in front of the figure. `units_high` is the picture height in scene units."""
    cam = bpy.data.cameras.new("camera")
    o = _link("camera", cam)
    cam.sensor_fit = "VERTICAL"
    cam.sensor_height = 24
    cam.lens = 24 * distance / units_high
    a = math.radians(above)
    o.location = Vector(center) + Vector((0, -math.cos(a), math.sin(a))) * distance
    o.rotation_euler = (math.radians(90) - a, 0, 0)
    scene = bpy.context.scene
    scene.camera = o
    scene.render.resolution_x, scene.render.resolution_y = width, height
    scene.render.resolution_percentage = 100


def cell_camera(scale):
    w, h = CELL
    high = h / UNIT
    camera(w * scale, h * scale, (0, 0, high / 2 - FOOT / UNIT), high)


def render(path, samples, threshold=0.02):
    s = bpy.context.scene
    s.render.engine = "CYCLES"
    c = s.cycles
    c.device = "GPU"
    c.samples, c.use_adaptive_sampling, c.adaptive_threshold = samples, True, threshold
    c.use_denoising, c.denoiser, c.denoising_input_passes = True, "OPENIMAGEDENOISE", "RGB_ALBEDO_NORMAL"
    c.denoising_use_gpu = True
    c.max_bounces, c.diffuse_bounces, c.glossy_bounces, c.transmission_bounces = 14, 3, 8, 12
    c.transparent_max_bounces = 8
    c.caustics_reflective = c.caustics_refractive = False
    c.sample_clamp_indirect = 6
    s.cycles_curves.shape = "RIBBONS"
    s.cycles_curves.subdivisions = 2
    s.render.film_transparent = True
    s.render.use_persistent_data = False
    s.view_settings.view_transform = "Khronos PBR Neutral"
    s.view_settings.look = "None"
    s.view_settings.exposure = 0.0
    s.render.image_settings.file_format = "PNG"
    s.render.image_settings.color_mode = "RGBA"
    s.render.image_settings.color_depth = "8"
    s.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
