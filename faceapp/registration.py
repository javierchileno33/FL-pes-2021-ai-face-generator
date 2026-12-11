import numpy as np
from scipy.interpolate import RBFInterpolator
from scipy.spatial import cKDTree
from .surface import render
from .vision import landmarks, expressive, squint


# Largest shift of a native vertex towards the photographed face (metres). Real jaw and cheek
# widths differ by 1-2 cm per side between players, so the old 12 mm cap flattened the shape.
LIMIT = .018


def anchors(parts):
    portrait,_,hair = render(parts)
    image_points,_ = landmarks(portrait)
    _,xyz,_ = render([s for s in parts if s.skin])
    y,x = np.nonzero(np.any(xyz!=0,axis=2))
    tree = cKDTree(np.column_stack((x,y)))
    _,nearest = tree.query(image_points[:468,:2])
    return image_points[:468], xyz[y[nearest],x[nearest]], portrait, hair


def similarity(a,b):
    ca,cb = a.mean(0),b.mean(0)
    u,sv,vt = np.linalg.svd((a-ca).T@(b-cb))
    sign = np.ones(3)
    sign[-1] = np.sign(np.linalg.det(u@vt))
    rot = (u*sign)@vt
    scale = np.sum(sv*sign)/np.sum((a-ca)**2)
    return scale*rot, cb-ca@(scale*rot)


def control_indices(xyz):
    indices = [1,4,33,263,152,10,61,291,234,454,168,17,13,14,98,327,172,397,70,300]
    dist = np.min(np.linalg.norm(xyz[:,None]-xyz[indices],axis=2),axis=1)
    while len(indices)<105 and dist.max()>.002:
        i = int(dist.argmax())
        indices.append(i)
        dist = np.minimum(dist,np.linalg.norm(xyz-xyz[i],axis=1))
    _,keep = np.unique(np.round(xyz[indices],5),axis=0,return_index=True)
    return np.array(indices)[np.sort(keep)]


class Registration:
    def __init__(self, image_points, xyz, views):
        self.xyz = np.asarray(xyz,dtype=float)
        self.indices = ids = control_indices(self.xyz)
        stable = [33,263,133,362,168,6,197,234,454,127,356,10,152]
        face_width = np.ptp(self.xyz[:,0])
        px_scale = face_width/np.ptp(image_points[:,0])
        # A smile or squint moves the mouth, cheeks and lower lids. Those offsets are an
        # expression, not the player's shape, so such views do not reshape that region.
        mouth = np.linalg.norm(self.xyz-self.xyz[[13,14]].mean(0),axis=1)
        mouth = np.clip(1-(mouth-.028)/.022,0,1)
        eyes = np.minimum(np.linalg.norm(self.xyz-self.xyz[[33,133]].mean(0),axis=1),
                          np.linalg.norm(self.xyz-self.xyz[[263,362]].mean(0),axis=1))
        eyes = np.clip(1-(eyes-.016)/.012,0,1)
        total = np.zeros_like(self.xyz)
        weights = 0.
        for v in views:
            observed = v["points"][:468]
            rot,shift = similarity(observed[stable],image_points[stable])
            delta = (observed@rot+shift-image_points)*px_scale*[1,-1,-.65]
            q = float(v["quality"])
            trust = (1-expressive(v)*mouth)*(1-.7*squint(v)*eyes)
            total += q*trust[:,None]*delta
            weights += q
        delta = total/max(weights,1e-9)
        # Keep rigged eyelids, lip seal, and the neck socket close to their native pivots.
        delta = np.clip(delta,-LIMIT,LIMIT)
        self.trouble = None
        self.trouble_level = 1.
        self.damped = 0
        self.protected = self.xyz[[33,133,263,362,13,14,61,291]]
        self.origin = self.xyz.mean(0)
        self.scale = face_width
        self.chin = self.xyz[152,1]
        self.rbf = RBFInterpolator((self.xyz[ids]-self.origin)/face_width,delta[ids],
                                   smoothing=.006,kernel="thin_plate_spline")
        self.surface = cKDTree(self.xyz)
        self.pivots = cKDTree(self.protected)
        self.strength = 1.
        self.fitted = self.warp(self.xyz)

    def warp(self,p):
        p = np.asarray(p)
        distance = self.surface.query(p)[0]
        pivot = self.pivots.query(p)[0]
        gate = np.exp(-(distance/.045)**2)*np.clip((p[:,1]-self.chin+.025)/.028,0,1)
        gate *= np.clip(pivot/.020,.02,1)
        delta = self.rbf((p-self.origin)/self.scale)
        if self.trouble is not None:
            # Only where triangles would fold is the shift reduced, not the whole face.
            near = self.trouble.query(p)[0]
            gate = gate*(1-(1-self.trouble_level)*np.exp(-(near/.012)**2))
        return p+self.strength*np.clip(delta,-LIMIT,LIMIT)*gate[:,None]

    def folded(self,parts):
        found = []
        for part in parts:
            delta = self.warp(part.pos)-part.pos
            t = part.pos[part.tri]
            old = np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0])
            new = t+delta[part.tri]
            now = np.cross(new[:,1]-new[:,0],new[:,2]-new[:,0])
            bad = (np.linalg.norm(old,axis=1)>1e-8)&(np.sum(old*now,axis=1)<.08*np.sum(old*old,axis=1))
            if bad.any():
                found.append(t[bad].reshape(-1,3))
        return np.vstack(found) if found else None

    def constrain(self,parts):
        """Keep adjacent native meshes connected: damp the fit locally where triangles would fold."""
        self.strength,self.trouble,self.damped = 1.,None,0
        self.fitted = self.warp(self.xyz)
        points = []
        for level in (.5,.25,.1,0.):
            bad = self.folded(parts)
            if bad is None:
                break
            points.append(bad)
            self.trouble = cKDTree(np.vstack(points))
            self.trouble_level = level
        if points:
            self.damped = len(np.vstack(points))
        # Last resort: scale the whole deformation down.
        for strength in (1.,.75,.5,.35,.2,.1):
            self.strength = strength
            if self.folded(parts) is None:
                self.fitted = self.warp(self.xyz)
                return strength
        raise ValueError("Registration would fold native triangles. Use a clearer frontal photograph.")

    def projection(self,view):
        """Fit the view camera then correct small local reprojection residuals."""
        _,ids = np.unique(np.round(self.fitted,5),axis=0,return_index=True)
        xyz = self.fitted[ids]
        observed = view["points"][ids,:2]
        centre = xyz.mean(0)
        x = np.column_stack(((xyz-centre)/self.scale,np.ones(len(xyz))))
        matrix = np.linalg.lstsq(x,observed,rcond=None)[0]
        residual = observed-x@matrix
        rbf = RBFInterpolator(x[:,:3],residual,smoothing=.002,kernel="thin_plate_spline")
        axis = -np.cross(matrix[:3,0],matrix[:3,1])
        axis /= np.linalg.norm(axis)
        def project(pos):
            a = (pos-centre)/self.scale
            return a@matrix[:3]+matrix[3]+rbf(a), pos@axis
        return project,axis

