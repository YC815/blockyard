# Blender 背景執行：blender -b -P bl_render.py -- <scene.glb> <cams.json> <輸出資料夾>
import bpy, sys, json, math
from mathutils import Matrix
argv = sys.argv[sys.argv.index("--") + 1:]
glb, cams_path, out = argv
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=glb)
for o in [o for o in bpy.data.objects if o.type == "LIGHT"]: bpy.data.objects.remove(o)  # scene.glb 自帶給遊戲引擎的燈，這裡不用（照 scene.json 自己打）
cams = json.load(open(cams_path))
sc = bpy.context.scene
sc.render.engine = "BLENDER_WORKBENCH"
sc.display.shading.light = "FLAT"
sc.display.shading.color_type = "TEXTURE"
sc.view_settings.view_transform = "Standard"
sc.display.shading.background_type = "VIEWPORT"
W, H = cams["width"], cams["height"]
sc.render.resolution_x, sc.render.resolution_y = W, H
sc.render.resolution_percentage = 100
cam_data = bpy.data.cameras.new("cam"); cam = bpy.data.objects.new("cam", cam_data); sc.collection.objects.link(cam); sc.camera = cam
cam_data.sensor_fit = "HORIZONTAL"; cam_data.sensor_width = 36.0
cam_data.lens = cams["fx"] * 36.0 / W
cam_data.shift_x = -(cams["cx"] - W / 2) / W
cam_data.shift_y = (cams["cy"] - H / 2) / W
cam_data.clip_start, cam_data.clip_end = 0.05, 50
G2B = Matrix(((1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))  # glTF → Blender 世界
CV2GL = Matrix(((1, 0, 0, 0), (0, -1, 0, 0), (0, 0, -1, 0), (0, 0, 0, 1)))
for f in cams["frames"]:
    cam.matrix_world = G2B @ Matrix(f["c2w"]) @ CV2GL
    sc.render.filepath = f"{out}/{f['name']}.png"
    bpy.ops.render.render(write_still=True)
