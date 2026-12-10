"""Hair colour presets and a detail-preserving recolour for native hair textures."""
import numpy as np

PRESETS = [("Black","#0f0d0c"),("Very dark brown","#1e140e"),("Dark brown","#2b1d14"),("Brown","#4a2f1d"),
           ("Chestnut","#6b3e22"),("Light brown","#8a6240"),("Dark blond","#a98448"),("Blond","#c8a45c"),
           ("Platinum","#e6dcc0"),("Ginger","#9a4b22"),("Auburn","#6e2f1c"),("Red","#8c2b1e"),
           ("Silver grey","#8d8d8d"),("White","#ebebeb"),("Blue black","#0b1220"),("Fantasy blue","#2a5fd0")]


def parse(colour):
    return [int(colour[i:i+2],16) for i in (1,3,5)]


def clean(options):
    """Validate the UI request and return hair settings (or None when nothing changes)."""
    if not options:
        return None
    colour = options.get("colour")
    if colour is not None:
        if not isinstance(colour,str) or len(colour)!=7 or colour[0]!="#":
            raise ValueError("Choose a valid hair colour.")
        parse(colour)
    out = dict(colour=colour,brightness=int(options.get("brightness",0)),grey=int(options.get("grey",0)),
               scale=float(options.get("scale",1)),height=float(options.get("height",0)))
    if not (-50<=out["brightness"]<=50 and 0<=out["grey"]<=100 and .92<=out["scale"]<=1.08
            and -.008<=out["height"]<=.008):
        raise ValueError("Hair adjustment outside the supported range.")
    if out==dict(colour=None,brightness=0,grey=0,scale=1.,height=0.):
        return None
    return out


def recolour(rgba,colour,brightness=0,grey=0):
    """Give the strands a new base colour while keeping their light and dark structure."""
    img = np.array(rgba,dtype=np.uint8)
    rgb = img[:,:,:3].astype(np.float32)
    visible = img[:,:,3]>128
    if np.count_nonzero(visible)<16:
        return img
    lum = rgb@np.array([.299,.587,.114],np.float32)
    reference = float(np.percentile(lum[visible],60))
    detail = np.clip((lum+6)/(reference+6),.2,2.4)
    target = np.array(parse(colour),np.float32) if colour else np.median(rgb[visible],axis=0)
    mix = grey/100*.9
    target = target*(1-mix)+np.array([176,176,176],np.float32)*mix
    out = target*(detail[...,None]**1.15)*(1+brightness/100)
    img[:,:,:3] = np.uint8(np.clip(out,0,255))
    return img
