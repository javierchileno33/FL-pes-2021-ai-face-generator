"""Multi-camera projection into existing native UVs, retaining unobserved template texels."""
import numpy as np
import cv2
from PIL import Image
from .surface import fragments
from .texture import read_texture, write_texture
from .face_colour import FaceColour, blend_skin
from .vision import expressive, squint
from .beard import stubble, grain

OUTER_LIPS = [61,185,40,39,37,0,267,269,270,409,291,375,321,405,314,17,84,181,91,146]


def prepare_view(parts,reg,view):
    project,axis = reg.projection(view)
    points = view["points"]
    origin = points[:468,:2].min(0)-15
    scale = 254/max(np.ptp(points[:468,:2],axis=0)+30)
    zmap = np.full((256,256),-np.inf,np.float32)
    projections = []
    for part in parts:
        xy,z = project(part.pos)
        projections.append((xy,z))
        for tri,y,x,weights in fragments((xy-origin)*scale,part.tri,256,256):
            zmap[y,x] = np.maximum(zmap[y,x],weights@z[tri])
    mask = np.uint8(view["mask"]==3)*255
    def cut(contour,grow):
        ring = points[contour,:2]
        centre = ring.mean(0)
        cv2.fillPoly(mask,[np.int32(centre+(ring-centre)*grow)],0)
    tight = 1+.45*squint(view)
    cut([33,160,158,133,153,144],tight)
    cut([362,385,387,263,373,380],tight)
    cut([78,81,13,311,308,402,14,178],1)
    if expressive(view)>.5:
        # Smiling lips and teeth stretched over closed native lips read as a twisted mouth.
        cut(OUTER_LIPS,1.18)
    edge = cv2.distanceTransform(mask,cv2.DIST_L2,3)/max(2,np.ptp(points[:468,0])*.045)
    return projections,axis,zmap,origin,scale,edge


def harmonise(native,photo,alpha,cover,work=256):
    """Log colour gain that carries the photographed skin tone onto the whole native skin.

    Inside the projected face it follows the photo's low frequencies; beyond it the gain
    spreads smoothly, so forehead, scalp, ears and neck take the same tone with no seam."""
    h,w = alpha.shape
    small = (work,max(1,round(work*h/w)))
    def down(a):
        return cv2.resize(np.ascontiguousarray(a,np.float32),small,interpolation=cv2.INTER_AREA)
    strong = down((alpha>.6)&cover)
    ratio = np.log(down(photo)+8)-np.log(down(native.astype(np.float32))+8)
    ratio = np.where(strong[...,None]>.99,ratio,0).clip(-.6,.6)
    m = (strong>.99).astype(np.float32)
    if m.sum()<20:
        return np.zeros((h,w,3),np.float32)
    overall = np.median(ratio[m>0],axis=0)
    def spread(sigma):
        num = cv2.GaussianBlur(ratio*m[...,None],(0,0),sigma)
        den = cv2.GaussianBlur(m,(0,0),sigma)[...,None]
        return num,den
    near,near_w = spread(work*.025)
    far,far_w = spread(work*.15)
    far = (far+.02*overall)/(far_w+.02)
    field = (near+.04*far)/(near_w+.04)
    return cv2.resize(field.astype(np.float32),(w,h),interpolation=cv2.INTER_LINEAR)


def bake(parts,reg,views,resolution,log,check=lambda:None,*,colour=FaceColour(),preview=None,beard=.7):
    skins = [p for p in parts if p.skin]
    prepared = [prepare_view(skins,reg,v) for v in views]
    directions = []
    for part in skins:
        _, weld = np.unique(np.round(part.pos,6),axis=0,return_inverse=True)
        normals = np.zeros((int(weld.max())+1,3))
        tris = part.pos[part.tri]
        area = np.cross(tris[:,1]-tris[:,0],tris[:,2]-tris[:,0])
        for corner in part.tri.T:
            np.add.at(normals,weld[corner],area)
        normals /= np.maximum(np.linalg.norm(normals,axis=1,keepdims=True),1e-12)
        directions.append(normals[weld])
    changed = 0
    for texture in sorted({p.tex for p in skins}):
        log("Baking "+texture.name)
        native = read_texture(texture)
        size = (resolution,max(1,round(resolution*native.height/native.width)))
        # The fourth PES channel is a material mask. Zero-alpha pixels still carry skin RGB.
        template = np.stack([np.asarray(band.resize(size,Image.Resampling.LANCZOS))
                             for band in native.split()],axis=-1)
        # Sample homologous cheek points to tint uncovered scalp, ears, and neck.
        from scipy.spatial import cKDTree
        samples = [p for p in skins if p.tex==texture]
        vertices = np.vstack([p.pos for p in samples])
        uv_samples = np.vstack([p.uv for p in samples])
        cheek = [50,101,118,205,280,330,347,425]
        nn = cKDTree(vertices).query(reg.fitted[cheek])[1]
        pixels = np.clip((uv_samples[nn]*size).astype(int),0,np.array(size)-1)
        donor = np.median(template[pixels[:,1],pixels[:,0],:3],axis=0)
        desired = []
        for v in views:
            coords = np.clip(np.int32(v["points"][cheek,:2]),0,np.array(v["rgb"].shape[1::-1])-1)
            desired.extend(v["rgb"][coords[:,1],coords[:,0]])
        desired = np.median(desired,axis=0)
        # Process in horizontal strips to keep the 4096 mode bounded on 8 GB cards.
        photo_all = np.zeros((size[1],size[0],3),np.float32)
        weight_all = np.zeros((size[1],size[0]),np.float32)
        soft_all = np.zeros_like(weight_all)
        beard_sum = np.zeros_like(weight_all)
        beard_weight = np.zeros_like(weight_all)
        cover = np.zeros(weight_all.shape,bool)
        for low in range(0,size[1],256):
            check()
            rows = min(256,size[1]-low)
            sums = photo_all[low:low+rows]
            weights = weight_all[low:low+rows]
            soft_edge = soft_all[low:low+rows]
            beard_rows = beard_sum[low:low+rows]
            beard_rows_w = beard_weight[low:low+rows]
            covered = cover[low:low+rows]
            for i,part in enumerate(skins):
                if part.tex!=texture:
                    continue
                uv = part.uv*np.array(size)-[.5,low+.5]
                for tri,y,x,bary in fragments(uv,part.tri,size[0],rows):
                    covered[y,x] = True
                    for v,(proj,axis,depth,origin,scale,edge) in zip(views,prepared):
                        xy,z = proj[i]
                        photo = bary@xy[tri]
                        where = np.int32(np.rint((photo-origin)*scale)).clip(0,255)
                        visible = (bary@z[tri]) >= depth[where[:,1],where[:,0]]-.002
                        h,w = edge.shape
                        valid = visible & (photo[:,0]>=0)&(photo[:,0]<w-1)&(photo[:,1]>=0)&(photo[:,1]<h-1)
                        if not valid.any():
                            continue
                        ix,iy = photo[valid].T
                        px,py = ix.astype(int),iy.astype(int)
                        angle = np.abs(bary[valid]@(directions[i][tri]@axis))
                        height = bary[valid]@part.pos[tri,1]
                        forehead = np.clip((reg.fitted[10,1]+.007-height)/.032,0,1)
                        jaw = np.clip((height-reg.fitted[152,1]+.017)/.033,0,1)
                        boundary = edge[py,px]
                        facing = np.clip(angle/.58,0,1)
                        factor = np.minimum(boundary,1)*facing**2*float(v["quality"])*forehead*jaw
                        # Facial hair density is sampled without the chin fade: beards live there.
                        density = v.get("beard")
                        if density is not None and density.any():
                            sx,sy = np.minimum(px,w-2),np.minimum(py,h-2)
                            fx,fy = ix-sx,iy-sy
                            d = (1-fy)*((1-fx)*density[sy,sx]+fx*density[sy,sx+1])+fy*((1-fx)*density[sy+1,sx]+fx*density[sy+1,sx+1])
                            fb = np.minimum(boundary,1)*facing**2*float(v["quality"])*forehead*(.35+.65*jaw)
                            use = fb>.015
                            if use.any():
                                by,bx = y[valid][use],x[valid][use]
                                beard_rows[by,bx] += d[use]*fb[use]
                                beard_rows_w[by,bx] += fb[use]
                        keep = factor>.015
                        if not keep.any():
                            continue
                        dx,dy = (ix-px)[:,None],(iy-py)[:,None]
                        pic = v["rgb"]
                        rgb = (1-dy)*((1-dx)*pic[py,px]+dx*pic[py,px+1])+dy*((1-dx)*pic[py+1,px]+dx*pic[py+1,px+1])
                        yy,xx = y[valid][keep],x[valid][keep]
                        sums[yy,xx] += rgb[keep]*factor[keep,None]
                        weights[yy,xx] += factor[keep]
                        # Widen the transition in photo/mesh space, independent of UV seams
                        # and of how many photographs cover a texel.
                        fade = np.minimum.reduce((boundary/3, facing,
                            (reg.fitted[10,1]+.007-height)/.065,
                            (height-reg.fitted[152,1]+.017)/.070)).clip(0,1)[keep]
                        soft_edge[yy,xx] = np.maximum(soft_edge[yy,xx],fade*fade*(3-2*fade))
        valid = weight_all>.015
        changed += int(valid.sum())
        photo_all[valid] /= weight_all[valid,None]
        # Feather every transition a little even at zero softness, so the photo fades
        # into the native forehead, ears and neck instead of ending as a visible mask.
        alpha_all = np.where(valid,.94*np.clip(weight_all/.25,0,1)*(.35+.65*soft_all),0)
        beard_density = None
        if beard>0 and beard_weight.max()>0:
            beard_density = np.where(beard_weight>.02,beard_sum/np.maximum(beard_weight,1e-6),0)
            # A texel seen only faintly keeps proportionally less facial hair.
            beard_density *= np.clip(beard_weight/.12,0,1)
            beard_density = cv2.GaussianBlur(beard_density.astype(np.float32),(0,0),max(1.,size[0]/700))
            if beard_density.max()<.04:
                beard_density = None
            else:
                colours = [v["beard_colour"] for v in views if "beard_colour" in v and v.get("beard") is not None and np.any(v["beard"])]
                beard_colour = np.mean(colours,axis=0) if colours else np.array([40.,32.,28.])
                dots = grain(size[0],size[1])
                log(f"Facial hair detected on {int((beard_density>.15).sum()):,} texels")
        gain = harmonise(template[:,:,:3],photo_all,alpha_all,cover)*(1-colour.match/100)
        for low in range(0,size[1],256):
            check()
            rows = slice(low,min(low+256,size[1]))
            strip = template[rows,:,:3]
            here = cover[rows]
            strip[here] = np.uint8(np.clip((strip[here]+8.)*np.exp(gain[rows][here])-8,0,255))
            photo_strip = photo_all[rows]
            if beard_density is not None:
                # Same grain on the native skin and on the projected photo, so the facial hair
                # survives whatever mix of the two the colour controls choose.
                dens = beard_density[rows]*here
                strip[:] = stubble(strip,dens,beard_colour,beard,dots[rows])
                photo_strip = stubble(np.uint8(np.clip(photo_strip,0,255)),dens,beard_colour,beard,dots[rows]).astype(np.float32)
            args = (strip,photo_strip,alpha_all[rows],soft_all[rows],donor,desired)
            if preview is None:
                strip[:] = blend_skin(*args,colour,auto=False)
            else:
                preview.add_strip(texture,size,low,*args)
        if preview is None:
            write_texture(texture,Image.fromarray(template))
    if changed<resolution*resolution*.009:
        raise ValueError("Insufficient visible skin coverage for a reliable UV bake")
    return changed

