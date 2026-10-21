# blender -b -P bl_top.py -- <glb> <out.png> <cx> <cz> <y_cam> <yaw_deg> <寬 m> <高 m> <px/m>（glTF 座標）
import bpy, sys, math
from mathutils import Euler
a = sys.argv[sys.argv.index("--") + 1:]
glb, out = a[0], a[1]; cx, cz, ycam, yaw, W, H, ppm = map(float, a[2:9])
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=glb)
for o in [o for o in bpy.data.objects if o.type == "LIGHT"]: bpy.data.objects.remove(o)  # scene.glb 自帶給遊戲引擎的燈，這裡不用（照 scene.json 自己打）
sc = bpy.context.scene
sc.render.engine = "BLENDER_WORKBENCH"; sc.display.shading.light = "FLAT"; sc.display.shading.color_type = "TEXTURE"
sc.view_settings.view_transform = "Standard"
sc.render.resolution_x, sc.render.resolution_y = int(W * ppm), int(H * ppm)
cd = bpy.data.cameras.new("c"); cd.type = "ORTHO"; cd.ortho_scale = max(W, H); cd.clip_start = 0.01; cd.clip_end = 10
co = bpy.data.objects.new("c", cd); sc.collection.objects.link(co); sc.camera = co
co.location = (cx, -cz, ycam)  # glTF (x, y, z) → Blender (x, −z, y)
# 往下看；畫面的右＝房間 +u、畫面的下＝房間 +v（跟 to_room 一致）
co.rotation_euler = Euler((0, 0, math.radians(-yaw)), "XYZ")  # 房間 +u（世界 XZ 的 (cos, sin)）在 Blender 是 (cos, −sin)
sc.render.filepath = out; bpy.ops.render.render(write_still=True)
