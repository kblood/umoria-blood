"""Generate a faceted, watertight humanoid and export its rig and clips."""
import argparse
import json
import sys
from dataclasses import asdict, dataclass
from math import cos, exp, pi, radians, sin
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent


@dataclass
class Design:
    name: str = "kobold"
    leg: float = 1.0
    torso: float = 1.0
    arm: float = 1.0
    width: float = 1.0
    bulk: float = 1.0
    head_scale: float = 1.0
    hunch: float = 0.19
    head: str = "snout"
    ears: float = 1.0
    tail: float = 1.0
    claws: bool = True
    clothes: bool = True
    tunic: bool = False
    boots: str = ""
    hair: str = ""
    weapon: bool = True
    sword: bool = False
    swing: float = 1.0
    skin: str = "a55238"
    underside: str = "e8a869"
    ear_color: str = "6a302f"
    cloth: str = "246360"
    leather: str = "40332e"
    horn: str = "f5cf93"
    blade: str = "96b7b3"
    iris: str = "ffcb51"


def linear(hex_color):
    rgb = [value / 255 for value in bytes.fromhex(hex_color)]
    if len(rgb) != 3:
        raise ValueError(f"Expected six hexadecimal digits: {hex_color}")
    return tuple(v / 12.92 if v <= .04045 else ((v + .055) / 1.055)**2.4 for v in rgb) + (1,)


def activate(obj):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def link(data):
    obj = bpy.data.objects.new(data.name, data)
    bpy.context.collection.objects.link(obj)
    return obj


class Surface:
    def __init__(self):
        self.vertices = []
        self.faces = []
        self.tags = []

    def rings(self, points, radii, sides, tag=None, horizontal=False):
        first = len(self.vertices)
        points = list(map(Vector, points))
        for index, (point, (a, b)) in enumerate(zip(points, radii)):
            if horizontal:
                u, v = Vector((1, 0, 0)), Vector((0, 1, 0))
            else:
                tangent = (points[min(index+1, len(points)-1)] - points[max(index-1, 0)]).normalized()
                u = (Vector((1, 0, 0)) - tangent * tangent.x).normalized()
                v = tangent.cross(u)
            for section in range(sides):
                angle = section * 2*pi / sides
                self.vertices.append(point + a*cos(angle)*u + b*sin(angle)*v)
        last = first + (len(points)-1)*sides
        faces = [tuple(first+j for j in reversed(range(sides))), tuple(last+j for j in range(sides))]
        for start in range(first, last, sides):
            for j in range(sides):
                a, b = start+j, start+(j+1)%sides
                faces.append((a, b, b+sides, a+sides))
        self.faces.extend(faces)
        self.tags.extend([tag] * len(faces))

    def ellipsoid(self, point, size, sides=12, tag=None):
        x, y, z = point
        a, b, c = size
        profile = [(-.98,.20),(-.78,.63),(-.42,.91),(0,1),(.42,.91),(.78,.63),(.98,.20)]
        self.rings([(x,y,z+c*h) for h,k in profile], [(a*k,b*k) for h,k in profile], sides, tag, True)

    def mesh(self, name):
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(self.vertices, [], self.faces)
        bm = bmesh.new()
        bm.from_mesh(mesh)
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        bm.to_mesh(mesh)
        bm.free()
        return link(mesh)


def segment_distance(point, start, end):
    axis = end-start
    t = max(0, min(1, (point-start).dot(axis)/axis.length_squared))
    return (point-start-t*axis).length


def bind(obj, rig, weights):
    groups = {bone.name: obj.vertex_groups.new(name=bone.name) for bone in rig.data.bones}
    for index, distribution in enumerate(weights):
        for name, strength in distribution:
            groups[name].add([index], strength, 'REPLACE')
    obj.parent = rig
    obj.modifiers.new("Skin", "ARMATURE").object = rig


def paint(obj, material, colors, domain='CORNER'):
    obj.data.materials.append(material)
    attr = obj.data.color_attributes.new(name="Palette", type="BYTE_COLOR", domain=domain)
    if domain == "POINT":
        for entry,color in zip(attr.data,colors):
            entry.color = color
    else:
        for polygon, color in zip(obj.data.polygons, colors):
            for index in polygon.loop_indices:
                attr.data[index].color = color
    obj.data.color_attributes.active_color = attr


def material(name, metallic):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    shader = nodes.get("Principled BSDF")
    shader.inputs["Metallic"].default_value = metallic
    shader.inputs["Roughness"].default_value = .64
    palette = nodes.new("ShaderNodeVertexColor")
    palette.layer_name = "Palette"
    mat.node_tree.links.new(palette.outputs["Color"], shader.inputs["Base Color"])
    return mat


def build(d):
    skin = Surface()
    gear = Surface()
    weapon = Surface()
    bones = {}

    def bone(name, start, end, parent=None):
        bones[name] = (Vector(start), Vector(end), parent)

    waist = .19 + .56*d.leg
    w, t, k = d.width, d.torso, d.bulk
    chest_z = waist+.19*t
    shoulder_z = waist+.44*t
    neck_z = waist+.52*t
    neck_y = -d.hunch
    h = d.head_scale
    head_z = neck_z+.22*h
    head_y = neck_y-.085*h
    bone("hips", (0,0,waist-.055), (0,.025,chest_z))
    bone("chest", (0,.025,chest_z), (0,neck_y,neck_z), "hips")
    bone("skull", (0,neck_y,neck_z), (0,head_y,head_z+.22*h), "chest")

    torso_rows = [
        (-.18, .015, .07, .08), (-.12,.025,.225,.15), (-.025,.02,.275,.173),
        (.13,.025,.242,.171), (.25,.033,.266,.192), (.39,.035,.317,.205),
        (.48,.012,.262,.174), (.56,-.052,.172,.137), (.59,neck_y,.104,.108)]
    skin.rings([(0,y,waist+z*t) for z,y,a,b in torso_rows],
               [(a*w*k,b*k) for z,y,a,b in torso_rows], 16, horizontal=True)
    skin.rings([(0,.005,shoulder_z-.08),(0,neck_y*.65,neck_z-.06),
                (0,head_y,neck_z+.12*h)], [(.15*w,.15),(.114*w,.114),(.13*h,.13*h)], 12)
    skin.ellipsoid((0,head_y,head_z), (.226*h,.211*h,.228*h))
    snout = d.head == "snout"
    if snout:
        skin.rings([(0,head_y-.08*h,head_z-.065*h),(0,head_y-.23*h,head_z-.087*h),
                    (0,head_y-.39*h,head_z-.106*h),(0,head_y-.435*h,head_z-.102*h)],
                   [(a*h,b*h) for a,b in [(.181,.133),(.163,.112),(.106,.071),(.064,.042)]], 12)
    else:
        skin.ellipsoid((0,head_y-.11*h,head_z-.111*h), (.152*h,.132*h,.105*h))
        skin.ellipsoid((0,head_y-.198*h,head_z-.02*h), (.055*h,.076*h,.073*h))
    for s in (-1,1):
        def hp(x,y,z):
            return (s*x*h, head_y+y*h, head_z+z*h)

        if d.ears:
            e = d.ears
            skin.rings([hp(.16,.035,.008),hp(.254,-.01,.046),
                        hp(.263+.128*e,.045,.089+.083*e),hp(.254+.255*e,.094,.084+.205*e)],
                       [(a*h,b*h) for a,b in [(.077,.095),(.043,.112),(.028,.075),(.007,.011)]], 9)
        eye_y = -.172 if snout else -.178
        gear.ellipsoid(hp(.142,eye_y,.034),(.068*h,.037*h,.046*h), 10, ("skull","shadow"))
        gear.ellipsoid(hp(.144,eye_y-.026,.036),(.045*h,.018*h,.028*h), 10, ("skull","gold"))
        gear.ellipsoid(hp(.139,eye_y-.042,.037),(.012*h,.008*h,(.025 if snout else .013)*h), 8, ("skull","shadow"))
        skin.rings([hp(.074,-.173,.066),hp(.141,-.177,.087),hp(.202,-.113,.092)],
                   [(.023*h,.032*h),(.031*h,.036*h),(.019*h,.021*h)], 8)
        if snout:
            gear.ellipsoid(hp(.049,-.402,-.073),(.023*h,.022*h,.012*h), 8, ("skull","shadow"))
            gear.ellipsoid(hp(.104,-.30,-.151),(.022*h,.024*h,.025*h), 7, ("skull","horn"))

    if d.hair:
        # A cap of hair over the crown and back of the skull, clear of the eyes and brow.
        gear.ellipsoid((0,head_y+.05*h,head_z+.09*h),(.233*h,.22*h,.16*h),10,("skull","hair"))

    if d.tail:
        tip = d.tail
        tail_points = [(0,.106,waist-.067),(0,.247,waist-.12),
                       (.06*tip,.247+.26*tip,waist-.13-.13*tip),
                       (.19*tip,.247+.49*tip,waist-.13-.11*tip),
                       (.29*tip,.247+.62*tip,waist-.13-.007*tip)]
        skin.rings(tail_points, [(a*k,b*k) for a,b in [(.114,.112),(.103,.091),
                    (.071,.061),(.04,.035),(.008,.009)]], 10)
        bone("tailBase",tail_points[0],tail_points[2],"hips")
        bone("tailTip",tail_points[2],tail_points[-1],"tailBase")

    for s, side in [(-1,"L"),(1,"R")]:
        hip = Vector((s*.197*w,.019,waist-.09))
        knee = Vector((s*.25*w,-.118,.17+.28*d.leg))
        ankle = Vector((s*.279*w,.017,.155))
        toe = Vector((s*.28*w,-.206,.072))
        shoulder = Vector((s*.289*w,.012,shoulder_z))
        elbow = shoulder+Vector((s*.17*w,.022,-.288*d.arm))
        wrist = elbow+Vector((s*.059*w,-.192*d.arm,-.213*d.arm))
        palm = wrist+Vector((s*.012,-.056,-.055))*d.arm
        hand_end = palm+Vector((s*.01,-.048,-.055))*d.arm
        for stem,a,b,parent in [
            ("thigh",hip,knee,"hips"),("shin",knee,ankle,"thigh"+side),("foot",ankle,toe,"shin"+side),
            ("arm",shoulder,elbow,"chest"),("forearm",elbow,wrist,"arm"+side),
            ("hand",wrist,hand_end,"forearm"+side)]:
            bone(stem+side,a,b,parent)
        skin.rings([hip+Vector((-s*.075*w,0,.088)),hip,hip.lerp(knee,.40),knee,
                    knee.lerp(ankle,.32),knee.lerp(ankle,.69),ankle],
                   [(a*k,b*k) for a,b in [(.115,.121),(.139,.15),(.116,.115),(.090,.088),
                    (.092,.087),(.063,.068),(.058,.059)]], 12)
        skin.ellipsoid((ankle.x,-.075,.086),(.101*k,.162,.083))
        for j in (-1,0,1):
            start = Vector((ankle.x+j*.041*k,-.127,.074))
            end = Vector((ankle.x+j*.069*k,-.259+abs(j)*.027,.049))
            skin.rings([start,start.lerp(end,.64),end],[(.041*k,.044),(.035*k,.033),(.022*k,.021)], 8)
            if d.claws:
                gear.rings([end+Vector((0,.027,.007)),end+Vector((0,-.013,.003)),
                            end+Vector((0,-.061,-.023))],[(.025*k,.023),(.021*k,.018),(.003,.003)],
                           7, ("foot"+side,"horn"))
        skin.rings([shoulder+Vector((-s*.106*w,0,.014)),shoulder,shoulder.lerp(elbow,.40),
                    elbow,elbow.lerp(wrist,.31),elbow.lerp(wrist,.70),wrist,palm,hand_end],
                   [(a*k,b*k) for a,b in [(.092,.099),(.134,.122),(.102,.104),(.075,.078),
                    (.092,.086),(.067,.070),(.057,.064),(.080,.077),(.058,.052)]], 12)
        skin.ellipsoid(palm+Vector((-s*.053,-.03,.024)),(.041*k,.059,.046),9)
        if side == "R" and d.weapon:
            grip = palm+Vector((0,-.018,-.022))
            weapon.rings([grip+Vector((0,.14,0)),grip+Vector((0,.10,0)),
                         grip+Vector((0,-.16,0))],[(.037,.036),(.028,.031),(.027,.031)],
                         8,("handR","leather"))
            if d.sword:
                # A straight sword: a cross-guard across the grip, then a long, narrow blade.
                weapon.ellipsoid(grip+Vector((0,-.135,0)),(.115,.024,.03),8,("handR","blade"))
                weapon.rings([grip+Vector((0,-.129,0)),grip+Vector((0,-.20,0)),
                             grip+Vector((0,-.36,0)),grip+Vector((0,-.56,0)),
                             grip+Vector((0,-.70,0)),grip+Vector((0,-.80,0))],
                             [(.016,.028),(.02,.036),(.018,.034),(.014,.026),(.009,.016),(.002,.003)],
                             4,("handR","blade"))
            else:
                weapon.rings([grip+Vector((0,-.129,0)),grip+Vector((0,-.166,0)),
                             grip+Vector((0,-.211,.002)),grip+Vector((0,-.316,.012)),
                             grip+Vector((0,-.451,.037)),grip+Vector((0,-.519,.094))],
                             [(.021,.031),(.027,.059),(.022,.052),(.019,.084),(.014,.064),(.003,.004)],
                             4,("handR","blade"))

    body = skin.mesh("Continuous body")
    activate(body)
    body.data.remesh_voxel_size = .021
    bpy.ops.object.voxel_remesh()
    smooth = body.modifiers.new("Relax union", "SMOOTH")
    smooth.factor = 1.15
    smooth.iterations = 4
    bpy.ops.object.modifier_apply(modifier=smooth.name)
    decimate = body.modifiers.new("Facets", "DECIMATE")
    decimate.ratio = min(1, 5100 / (2*len(body.data.polygons)))
    bpy.ops.object.modifier_apply(modifier=decimate.name)
    triangulate = body.modifiers.new("Triangles", "TRIANGULATE")
    bpy.ops.object.modifier_apply(modifier=triangulate.name)

    bm = bmesh.new()
    bm.from_mesh(body.data)
    seen = {next(iter(bm.verts))} if bm.verts else set()
    queue = list(seen)
    for vertex in queue:
        for edge in vertex.link_edges:
            other = edge.other_vert(vertex)
            if other not in seen:
                seen.add(other)
                queue.append(other)
    if len(seen) != len(bm.verts) or any(not edge.is_manifold for edge in bm.edges):
        raise ValueError("Body union is disconnected or nonmanifold. Use the documented ranges.")
    bm.free()

    rig = link(bpy.data.armatures.new("Humanoid rig"))
    activate(rig)
    bpy.ops.object.mode_set(mode="EDIT")
    for name,(start, end, parent) in bones.items():
        joint = rig.data.edit_bones.new(name)
        joint.head = start
        joint.tail = start+Vector((0,.13,0))
        if parent:
            joint.parent = rig.data.edit_bones[parent]
    bpy.ops.object.mode_set(mode="OBJECT")

    def weights(point):
        distances = []
        for name,(start,end,parent) in bones.items():
            distance = segment_distance(point,start,end)
            # Favor the head, feet and hands once past their joint planes.
            if name == "skull" and point.z > neck_z+.08*h:
                distance *= .52
            if name == "chest" and abs(point.x) < .23*w and point.z > chest_z:
                distance *= .76
            if name.startswith("tail") and point.y > .27:
                distance *= .63
            distances.append((distance,name))
        distances.sort()
        closest = distances[0][0]
        candidates = [(name, exp(-(distance**2-closest**2)/.0060))
                      for distance,name in distances[:4]]
        total = sum(weight for name,weight in candidates)
        return [(name,weight/total) for name,weight in candidates]

    bind(body, rig, (weights(vertex.co) for vertex in body.data.vertices))
    palette = {key: linear(getattr(d,key)) for key in
               ("skin","underside","ear_color","cloth","leather","horn","blade","iris")}
    palette.update(shadow=linear("2a201f"),gold=palette["iris"],boots=linear(d.boots or "2a201f"),
                   hair=linear(d.hair or "2a201f"))
    matte = material("Dyed surfaces", 0)
    metal = material("Blade and grip", .32)

    def fade(value, lower, upper):
        f = max(0, min(1, (value-lower)/(upper-lower)))
        return f*f*(3-2*f)

    def mix(a,b,f):
        return tuple(x+(y-x)*f for x,y in zip(a,b))

    def body_color(vertex):
        x,y,z = vertex.co
        normal = vertex.normal
        shade = 1 + .071*sin(14*y+17*z)*sin(13*x-6*z)
        color = tuple(min(1,c*shade) for c in palette["skin"][:3])+(1,)
        front = fade(-normal.y,.23,.70)
        ear = fade(z,neck_z+.065*h,neck_z+.14*h)*fade(abs(x),.268*h,.34*h)
        color = mix(color,palette["ear_color"],ear*front)
        chest = fade(z,waist+.065,waist+.18)* (1-fade(z,shoulder_z-.035,neck_z+.04))
        chest *= 1-fade(abs(x),.095*w,.234*w)
        jaw = (1-fade(y,head_y-.26*h,head_y-.16*h))*(1-fade(z,head_z-.105*h,head_z-.038*h))
        color = mix(color,palette["underside"],max(chest*front,jaw*fade(z,neck_z-.04,neck_z+.04)))
        if snout:
            muzzle = fade(-y,-head_y+.17*h,-head_y+.23*h)
            lip = abs(z-(head_z-.133*h+.13*(y-head_y+.40*h)))
            color = mix(color,palette["ear_color"],muzzle*(1-fade(lip,.006*h,.026*h))*.76)
            if d.tail:
                dorsal = fade(y,.29,.43)*fade(normal.z,.15,.65)
                bars = fade(sin((y+.20*x)*48),.03,.86)
                color = mix(color,palette["ear_color"],dorsal*bars*.62)
        worn = 0
        if d.clothes:
            hem = waist-.166+.074*min(1,abs(x)/(.22*w))+.024*(x > 0)
            worn = fade(z,hem-.021,hem+.023)*(1-fade(z,waist+.073,waist+.102))
            worn *= (1-fade(y,.164*k,.227*k))*(1-fade(abs(x),.254*w*k,.324*w*k))
            color = mix(color,palette["cloth"],worn)
        if d.tunic:
            # A tunic covers the chest up to the shoulders. The arms stay bare.
            bodice = fade(z,waist+.05,waist+.09)*(1-fade(z,shoulder_z-.07,shoulder_z-.03))
            bodice *= 1-fade(abs(x),.17*w,.2*w)
            color = mix(color,palette["cloth"],bodice)
            worn = max(worn,bodice)
        if d.clothes or d.tunic:
            belt = fade(z,waist+.008,waist+.029)*(1-fade(z,waist+.057,waist+.083))
            color = mix(color,palette["leather"],belt*worn)
        if d.boots:
            # Boots cover the feet and the shins up to just above the ankle.
            color = mix(color,palette["boots"],1-fade(z,.235,.285))
        return color

    body.data.update()
    paint(body, matte, (body_color(vertex) for vertex in body.data.vertices), "POINT")

    if d.clothes:
        # A small central apron sits outside the fitted dyed wrap.
        apron = Surface()
        apron.rings([(0,-.157*k,waist+.048),(0,-.187*k,waist-.041),
                     (-.01*w,-.213*k,waist-.168),(-.025*w,-.203*k,waist-.247)],
                    [(.118*w,.032),(.123*w,.026),(.082*w,.021),(.045*w,.014)],
                    6, horizontal=True)
        apron_obj = apron.mesh("Folded apron")
        paint(apron_obj,matte,(palette["cloth"] for face in apron_obj.data.polygons))
        bind(apron_obj,rig,([("hips",1)] for vertex in apron_obj.data.vertices))
        gear.ellipsoid((.082*w,-.187*k,waist+.042),(.035,.025,.038),8,("hips","horn"))

    def attach(surface, name, mat):
        if not surface.faces:
            return
        obj = surface.mesh(name)
        paint(obj, mat, (palette[key] for bone,key in surface.tags))
        by_vertex = {}
        for face,(bone,key) in zip(obj.data.polygons,surface.tags):
            for vertex in face.vertices:
                by_vertex[vertex] = [(bone,1)]
        bind(obj, rig, (by_vertex[i] for i in range(len(obj.data.vertices))))

    attach(gear,"Eyes, teeth and talons",matte)
    attach(weapon,"Weapon",metal)
    return rig, head_z+.31*h


def animate(rig, d):
    rig.animation_data_create()
    scene = bpy.context.scene
    scene.render.fps = 24
    scene.frame_start = 0
    for clip,length in [("idle",64),("walk",24),("attack",32),("hit",12),("death",36)]:
        action = bpy.data.actions.new(clip)
        action.use_fake_user = True
        rig.animation_data.action = action
        for frame in range(0,length+1,2):
            angle = 2*pi*frame/length
            v,w = sin(angle),cos(angle)
            pose = dict(chest=(2+2*v,0,-3),skull=(-2,3*w,3),
                        armR=(-8+2*v,4,0),armL=(5,-4,0),forearmL=(-8,0,0),
                        tailBase=(2*v,0,8*v),tailTip=(0,0,12*sin(angle-.8)))
            location = (0,0,.008*v)
            if clip == "walk":
                location = (.022*v,0,-.019*cos(2*angle)+.014)
                pose.update(chest=(4,3*v,7*w),skull=(-4,0,-6*w))
                for side,s in [("R",1),("L",-1)]:
                    bend = 5+30*max(0,s*v)
                    thigh = 22*s*w-.43*bend
                    pose["thigh"+side] = (thigh,0,0)
                    pose["shin"+side] = (bend,0,0)
                    pose["foot"+side] = (-thigh-bend+8*max(0,s*v),0,0)
                    pose["arm"+side] = (-20*s*w,5*s,0)
            if clip == "attack":
                keys = [(0,0,0),(6,.66,0),(12,1,0),(14,.74,.27),(18,0,1),(22,0,.82),(26,0,.36),(32,0,0)]
                for (a,u,f),(b,next_u,next_f) in zip(keys,keys[1:]):
                    if a <= frame <= b:
                        q = (frame-a)/(b-a)
                        u += (next_u-u)*q
                        f += (next_f-f)*q
                        break
                # The swing is scaled by `swing`: the wind-up and follow-through go further.
                u, f = u*d.swing, f*d.swing
                location = (-.037*u+.046*f,.035*u-.07*f,-.025*u-.025*f)
                pose.update(chest=(2-12*u+16*f,6*u-5*f,-3+27*u-29*f),
                            skull=(-2+8*u-11*f,0,3-19*u+21*f),
                            armR=(-8-107*u-34*f,4+12*u,18*u-14*f),
                            forearmR=(-32*u+11*f,0,0), handR=(12*u+8*f,0,12*u),
                            armL=(5-31*u+29*f,-4-12*f,0),
                            tailBase=(9*u-10*f,0,-14*u+13*f))
                for side in ("R","L"):
                    pose["thigh"+side] = (-12*u-12*f,0,0)
                    pose["shin"+side] = (22*u+22*f,0,0)
                    pose["foot"+side] = (-10*u-10*f,0,0)
            if clip == "hit":
                # A flinch: the chest and head snap back and the arms fly out, then the body settles.
                k = sin(pi*frame/length)
                location = (0,.05*k,0)
                pose.update(chest=(-11*k,0,0),skull=(-16*k,0,0),armR=(-8+34*k,4,0),armL=(5+26*k,-4,0))
            if clip == "death":
                # The body falls backwards: the hips tip over and the back settles on the floor.
                s = min(1,max(0,(frame/length-.1)/.6))
                f = s*s*(3-2*s)
                location = (0,0,-.57*f)
                pose.update(hips=(-88*f,0,0),chest=(-4*f,0,0),skull=(-8*f,0,0),
                            armR=(-8-40*f,4,20*f),armL=(5-30*f,-4,-20*f))
            for joint in rig.pose.bones:
                joint.rotation_mode = "XYZ"
                joint.rotation_euler = tuple(map(radians,pose.get(joint.name,(0,0,0))))
                joint.keyframe_insert("rotation_euler",frame=frame)
            rig.pose.bones["hips"].location = location
            rig.pose.bones["hips"].keyframe_insert("location",frame=frame)
    rig.animation_data.action = bpy.data.actions["idle"]
    scene.frame_set(0)


def render(rig, height, output):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 10
    scene.cycles.use_denoising = True
    scene.render.resolution_x = scene.render.resolution_y = 600
    scene.render.resolution_percentage = 100
    scene.world = bpy.data.worlds.new("Slate")
    scene.world.color = (.055,.07,.092)
    scene.view_settings.view_transform = "AgX"

    def aim(obj,target):
        obj.rotation_euler = (Vector(target)-obj.location).to_track_quat("-Z","Y").to_euler()

    for p,power,color in [((-3,-4,5),570,(1,.82,.67)),((4,-3,3),340,(.64,.82,1)),
                           ((1,3,4),720,(.49,.78,1))]:
        lamp = link(bpy.data.lights.new("Softbox","AREA"))
        lamp.location = p
        lamp.data.energy = power
        lamp.data.size = 3.2
        lamp.data.color = color
        aim(lamp,(0,0,height*.55))
    camera = link(bpy.data.cameras.new("Portrait"))
    scene.camera = camera
    camera.data.type = "ORTHO"
    output.mkdir(exist_ok=True)
    shots = [
        ("front",0,0,"idle",0,1.24),("side",90,0,"idle",0,1.24),("back",180,0,"idle",0,1.24),
        ("quarter",-33,12,"idle",0,1.24),("game",-38,44,"idle",0,1.24),
        ("walk",-48,18,"walk",4,1.26),("walk2",42,22,"walk",16,1.26),
        ("attack",40,14,"attack",12,1.53),("attack2",46,24,"attack",18,1.37)]
    for name,azimuth,elevation,clip,frame,scale in shots:
        rig.animation_data.action = bpy.data.actions[clip]
        scene.frame_set(frame)
        a,e = map(radians,(azimuth,elevation))
        target = Vector((0,-.10,height*(.60 if name == "attack" else .49)))
        camera.location = target+6*Vector((sin(a)*cos(e),-cos(a)*cos(e),sin(e)))
        camera.data.ortho_scale = height*scale
        aim(camera,target)
        scene.render.filepath = str(output / f"{name}.png")
        bpy.ops.render.render(write_still=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, help="JSON overrides for Design defaults")
    parser.add_argument("--no-renders", action="store_true")
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else [])
    overrides = json.loads(args.config.read_text()) if args.config else {}
    design = Design(**(asdict(Design()) | overrides))
    if not design.name or not design.name.replace("-","").replace("_","").isalnum():
        parser.error("Use letters, numbers, hyphens or underscores for name")
    if design.head not in {"snout","flat"}:
        parser.error("head must be snout or flat")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    rig,height = build(design)
    animate(rig,design)
    triangles = sum(len(p.vertices)-2 for obj in bpy.context.scene.objects if obj.type == "MESH"
                    for p in obj.data.polygons)
    if triangles >= 10000:
        raise ValueError(f"Triangle budget exceeded: {triangles}")
    print(f"TRIANGLES {triangles}",flush=True)
    bpy.ops.export_scene.gltf(filepath=str(HERE / f"{design.name}.glb"), export_animation_mode="ACTIONS",
                              export_force_sampling=True, export_yup=True)
    if not args.no_renders:
        render(rig,height,HERE / ("renders" if design.name == "kobold" else f"renders-{design.name}"))


if __name__ == "__main__":
    main()
