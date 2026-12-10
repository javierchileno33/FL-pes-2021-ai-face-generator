import json
from pathlib import Path
import subprocess
import tempfile
from PIL import Image
from .runtime import ASSETS, blender
from .surface import camera
from .texture import read_texture

JOB = "thumb_job"


def prepare(parts,folder):
    """Write what a thumbnail render needs into <folder>/thumb_job (cheap, no Blender)."""
    centre,scale = camera(parts,320)
    job = Path(folder)/JOB
    job.mkdir(parents=True,exist_ok=True)
    textures = {}
    meshes = []
    for part in parts:
        if part.tex not in textures:
            name = str(len(textures))+".png"
            image = read_texture(part.tex)
            image.thumbnail((512,512))
            image.save(job/name)
            textures[part.tex] = name
        meshes.append(dict(pos=part.pos.tolist(),tri=part.tri.tolist(),uv=part.uv.tolist(),
                           texture=textures[part.tex],alpha=part.hair))
    (job/"scene.json").write_text(json.dumps(dict(meshes=meshes,centre=centre.tolist(),span=320/scale,
                                                  output="../thumbnail.png")))


def render_pending(root,log=print,chunk=30):
    """Render every pending thumbnail with a single Blender process per chunk."""
    import shutil
    pending = [p for p in sorted(Path(root).glob("*/"+JOB+"/scene.json"))
               if not (p.parent.parent/"thumbnail.png").exists()]
    for low in range(0,len(pending),chunk):
        group = pending[low:low+chunk]
        log(f"Rendering hairstyle thumbnails {low+1}-{low+len(group)} of {len(pending)}")
        with tempfile.TemporaryDirectory() as tmp:
            listing = Path(tmp)/"jobs.json"
            listing.write_text(json.dumps(dict(jobs=[str(p.resolve()) for p in group])))
            args = [blender(),"-b","--factory-startup","--python-exit-code","1","--python",
                    ASSETS/"scripts/blender_thumbnail.py","--",listing]
            proc = subprocess.run(args,capture_output=True,text=True,errors="replace",
                                  timeout=120+40*len(group))
        if proc.returncode:
            log("Blender thumbnail batch failed. "+(proc.stdout+proc.stderr)[-600:])
        for line in proc.stdout.splitlines():
            if line.startswith(("Renderer ","Thumbnail failed")):
                log(line)
    for scene in Path(root).glob("*/"+JOB+"/scene.json"):
        record = scene.parent.parent
        if (record/"thumbnail.png").exists():
            shutil.rmtree(scene.parent,ignore_errors=True)
        elif (record/"front.png").exists():
            # Keep the library usable even if Blender failed: use the flat preview.
            Image.open(record/"front.png").convert("RGB").resize((256,256)).save(record/"thumbnail.png")
            shutil.rmtree(scene.parent,ignore_errors=True)


def thumbnail(parts,dest,log=print):
    prepare(parts,dest.parent)
    render_pending(dest.parent.parent,log)
