# blender -b -P bl_tour.py -- <scene.glb> <scene.json> <cams.json> <輸出資料夾>：導覽影片逐幀渲染（scan game tour 呼叫）。
# 打光同 scan/tools/game/bl_lit.py（照 scene.json 的燈，模擬網頁的 lit），加環境光遮蔽、柔和陰影；每幀印 TOUR_FRAME 給呼叫端算進度。
import bpy, sys, json
from mathutils import Matrix
a = sys.argv[sys.argv.index("--") + 1:]
glb, sj, cams_path, out = a
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=glb)
for o in [o for o in bpy.data.objects if o.type == "LIGHT"]: bpy.data.objects.remove(o)  # scene.glb 自帶給遊戲引擎的燈，這裡不用（照 scene.json 自己打）
info = json.load(open(sj)); cams = json.load(open(cams_path))
sc = bpy.context.scene
sc.render.engine = "BLENDER_EEVEE"; sc.view_settings.view_transform = "Standard"
ee = sc.eevee
ee.taa_render_samples = 24; ee.use_gtao = True; ee.gtao_distance = 0.6; ee.use_soft_shadows = True; ee.shadow_cube_size = "1024"
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (1, 1, 1, 1); w.node_tree.nodes["Background"].inputs[1].default_value = 0.45
for p in info.get("lights", []):
    ld = bpy.data.lights.new("p", "POINT"); ld.energy = 50; ld.shadow_soft_size = 0.3
    lo = bpy.data.objects.new("p", ld); sc.collection.objects.link(lo); lo.location = (p[0], -p[2], p[1])
W, H = cams["width"], cams["height"]
sc.render.resolution_x, sc.render.resolution_y = W, H; sc.render.resolution_percentage = 100
cd = bpy.data.cameras.new("cam"); cam = bpy.data.objects.new("cam", cd); sc.collection.objects.link(cam); sc.camera = cam
cd.sensor_fit = "HORIZONTAL"; cd.sensor_width = 36.0; cd.lens = cams["fx"] * 36.0 / W
cd.shift_x = -(cams["cx"] - W / 2) / W; cd.shift_y = (cams["cy"] - H / 2) / W; cd.clip_start = 0.05
G2B = Matrix(((1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1))); CV2GL = Matrix(((1, 0, 0, 0), (0, -1, 0, 0), (0, 0, -1, 0), (0, 0, 0, 1)))
for f in cams["frames"]:
    cam.matrix_world = G2B @ Matrix(f["c2w"]) @ CV2GL
    sc.render.filepath = f"{out}/{f['name']}.png"; bpy.ops.render.render(write_still=True)
    print("TOUR_FRAME", f["name"], flush=True)
