"""Invoked by Blender 4.5 or newer (5.x) in background mode."""
import json
import os
import sys
import bpy
from mathutils import Vector



def render(cfg,base,first):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 3
    scene.cycles.use_denoising = True
    prefs = bpy.context.preferences.addons["cycles"].preferences
    try:
        if os.environ.get("PES_THUMBNAIL_CPU") == "1":
            scene.cycles.device = "CPU"
            scene.render.threads_mode = "FIXED"
            scene.render.threads = 2
        else:
            prefs.compute_device_type = "CUDA"
            prefs.refresh_devices()
            for device in prefs.devices:
                device.use = device.type=="CUDA"
            if any(d.use for d in prefs.devices):
                scene.cycles.device = "GPU"
    except (TypeError,RuntimeError):
        scene.cycles.device = "CPU"
    if first:
        print("Renderer "+scene.cycles.device,flush=True)
    materials = {}
    for i,part in enumerate(cfg["meshes"]):
        mesh = bpy.data.meshes.new("Native geometry")
        mesh.from_pydata([(x,-z,y) for x,y,z in part["pos"]],[],part["tri"])
        mesh.update()
        obj = bpy.data.objects.new("Surface "+str(i),mesh)
        scene.collection.objects.link(obj)
        uv = mesh.uv_layers.new()
        for loop in mesh.loops:
            u,v = part["uv"][loop.vertex_index]
            uv.data[loop.index].uv = (u,1-v)
        key = (part["texture"],part["alpha"])
        if key not in materials:
            mat = bpy.data.materials.new("Native base colour")
            if hasattr(mat,"use_nodes") and not mat.use_nodes:
                mat.use_nodes = True
            nodes = mat.node_tree.nodes
            image = nodes.new("ShaderNodeTexImage")
            image.image = bpy.data.images.load(os.path.join(base,key[0]),check_existing=True)
            shader = nodes.get("Principled BSDF") or next((n for n in nodes if n.type=="BSDF_PRINCIPLED"),None)
            if shader is None:
                shader = nodes.new("ShaderNodeBsdfPrincipled")
                output = nodes.get("Material Output") or nodes.new("ShaderNodeOutputMaterial")
                mat.node_tree.links.new(shader.outputs["BSDF"],output.inputs["Surface"])
            mat.node_tree.links.new(image.outputs["Color"],shader.inputs["Base Color"])
            if key[1]:
                mat.node_tree.links.new(image.outputs["Alpha"],shader.inputs["Alpha"])
            shader.inputs["Roughness"].default_value = .78
            materials[key] = mat
        mesh.materials.append(materials[key])
        for poly in mesh.polygons:
            poly.use_smooth = True

    x,y,z = cfg["centre"]
    target = Vector((x,-z,y))
    cam = bpy.data.objects.new("Portrait camera",bpy.data.cameras.new("Portrait"))
    scene.collection.objects.link(cam)
    cam.location = target+Vector((.095,-.77,.032))
    cam.rotation_euler = (target-cam.location).to_track_quat("-Z","Y").to_euler()
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = cfg["span"]*1.07
    scene.camera = cam
    scene.world = bpy.data.worlds.new("Studio")
    if hasattr(scene.world,"use_nodes") and not scene.world.use_nodes:
        scene.world.use_nodes = True
    wnodes = scene.world.node_tree.nodes
    background = wnodes.get("Background") or next((n for n in wnodes if n.type=="BACKGROUND"),None)
    if background is None:
        background = wnodes.new("ShaderNodeBackground")
        output = wnodes.get("World Output") or wnodes.new("ShaderNodeOutputWorld")
        scene.world.node_tree.links.new(background.outputs["Background"],output.inputs["Surface"])
    background.inputs[0].default_value = (.45,.45,.45,1)
    light = bpy.data.lights.new("Softbox","AREA")
    light.energy = 13
    light.shape = "DISK"
    light.size = .65
    lamp = bpy.data.objects.new("Softbox",light)
    scene.collection.objects.link(lamp)
    lamp.location = target+Vector((-.45,-.65,.58))
    lamp.rotation_euler = (target-lamp.location).to_track_quat("-Z","Y").to_euler()
    scene.render.resolution_x = scene.render.resolution_y = 256
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = os.path.join(base,cfg["output"])
    bpy.ops.render.render(write_still=True)



jobs = json.load(open(sys.argv[sys.argv.index("--")+1],encoding="utf8"))["jobs"]
for n,job in enumerate(jobs):
    base = os.path.dirname(job)
    try:
        render(json.load(open(job,encoding="utf8")),base,n==0)
    except Exception as exc:
        print("Thumbnail failed for "+base+": "+str(exc),flush=True)
