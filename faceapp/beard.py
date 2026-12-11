"""Facial hair (moustache, stubble, beard) detected in a photo and re-created as texture detail.

Portraits are small and soft, so the projected photo alone turns stubble into a grey smudge or
loses it. Here the *amount* of facial hair is measured per photo pixel (a density map, 0..1), then
the bake adds fine strand-like grain at the native texture resolution, in proportion to it."""
import cv2
import numpy as np

# MediaPipe 468-point face mesh indices.
JAW = [234, 93, 132, 58, 172, 136, 150, 149, 176, 148, 152, 377, 400, 378, 379, 365, 397, 288, 361, 323, 454]
CHEEK_LEFT, CHEEK_RIGHT = [117, 118, 101, 205, 50], [346, 347, 330, 425, 280]
MOUSTACHE = [48, 64, 98, 97, 2, 326, 327, 294, 278, 331, 267, 0, 37, 102]
OUTER_LIPS = [61, 185, 40, 39, 37, 0, 267, 269, 270, 409, 291, 375, 321, 405, 314, 17, 84, 181, 91, 146]
FOREHEAD = [10, 109, 67, 103, 54, 21, 71, 68, 104, 69, 108, 151, 337, 299, 333, 298, 301, 298]
SKIN_REFERENCE = [168, 6, 197, 195, 5, 4, 8, 9, 151, 107, 66, 105, 336, 296, 334]


def _poly(shape, points, grow=1., centre=None):
    mask = np.zeros(shape, np.uint8)
    points = np.asarray(points, float)
    centre = points.mean(0) if centre is None else centre
    cv2.fillPoly(mask, [np.int32(np.round(centre + (points - centre) * grow))], 255)
    return mask.astype(np.float32) / 255


def facial_hair(rgb, mask, pts):
    """Return (density HxW float32 in 0..1, hair colour RGB float[3]).

    Density is high where the lower face (moustache zone, chin, jaw, cheeks) is clearly darker
    than the clean skin of the forehead and nose bridge."""
    h, w = mask.shape
    xy = np.asarray(pts[:468, :2], float)
    face_width = max(float(np.ptp(xy[:, 0])), 1.)
    skin = (mask == 3).astype(np.uint8)
    lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
    light = lab[..., 0] * (100 / 255)
    # Reference: clean skin that men do not grow hair on (nose bridge, brow, forehead).
    ref_area = _poly((h, w), xy[SKIN_REFERENCE], 1.35) > 0
    ref_area &= skin > 0
    # Hairline pixels and brows would drag the reference down; keep the brighter 70%.
    values = light[ref_area]
    if values.size < 60:
        return np.zeros((h, w), np.float32), np.array([30., 24., 20.])
    reference = float(np.percentile(values, 65))
    # Under-lip and nostril shadows are not hair: remove lips and the nostril/philtrum hollow.
    lips = cv2.dilate(_poly((h, w), xy[OUTER_LIPS], 1.0), np.ones((3, 3), np.uint8),
                      iterations=max(1, int(face_width * .006)))
    nose_y = xy[2, 1]
    zone = np.maximum(_poly((h, w), xy[JAW], 1.0), _poly((h, w), xy[MOUSTACHE], 1.1))
    rows = np.arange(h)[:, None]
    # Beard zone starts under the nostrils; cheeks above the mouth corners stay clean-shaven
    # unless they are clearly dark (side burns merge into the beard).
    below = np.clip((rows - (nose_y - .03 * face_width)) / (.06 * face_width), 0, 1)
    zone *= below * (1 - lips)
    # Pixel darkness relative to clean skin, 0 at -9 L*, 1 at -26 L*. Scales with the reference
    # so pale and dark skin are judged by the same ratio.
    drop = (reference - light) / max(reference, 20) * 100
    raw = np.clip((drop - 11) / 24, 0, 1)
    # Stubble is fine and speckled, so judge it over a patch, not pixel by pixel.
    sigma = max(1.2, face_width * .012)
    density = cv2.GaussianBlur(raw * skin, (0, 0), sigma) / np.maximum(
        cv2.GaussianBlur(skin.astype(np.float32), (0, 0), sigma), .05)
    density = np.clip(density, 0, 1) * zone * skin
    # An open dark region (shadow, tan line) is not a beard: demand it covers a decent area.
    area = float(zone.sum())
    if area < 100 or float(density.sum()) / area < .05:
        return np.zeros((h, w), np.float32), np.array([30., 24., 20.])
    dark = (density > .45) & (zone > .5)
    colour = np.median(rgb[dark], axis=0) if dark.sum() > 25 else np.array([60., 48., 40.])
    return density.astype(np.float32), np.asarray(colour, np.float32)


def grain(width, height, seed=7):
    """Stubble speckle for a whole texture (0..1), continuous across processing strips."""
    rng = np.random.default_rng(seed)
    fine = cv2.GaussianBlur(rng.standard_normal((height, width)).astype(np.float32), (0, 0), max(.6, width / 2600))
    fine /= max(float(fine.std()), 1e-6)
    # Large-scale clumping so growth looks patchy like real stubble instead of uniform noise.
    small = rng.standard_normal((max(8, height // 24), max(8, width // 24))).astype(np.float32)
    clump = cv2.GaussianBlur(cv2.resize(small, (width, height), interpolation=cv2.INTER_CUBIC), (0, 0), width / 400)
    clump /= max(float(clump.std()), 1e-6)
    return np.clip((fine - .1 + .25 * clump) * .55, 0, 1)


def stubble(rgb, density, colour, strength, dots):
    """Darken an RGB uint8 strip with facial hair: `density` 0..1 per texel (projected photos),
    `strength` 0..1, `dots` the matching rows of grain()."""
    if strength <= 0 or not np.any(density > .02):
        return rgb
    d = np.clip(density, 0, 1)
    # An even shadow (follicles under the skin) plus visible individual hairs.
    amount = d * strength * (.32 + .6 * dots * np.minimum(1, d * 1.6))
    # Dense growth (moustache, full beard) tends to solid hair.
    amount = np.clip(amount + np.clip(d - .75, 0, 1) * .8 * strength, 0, .88)
    dark = np.minimum(np.asarray(colour, np.float32) * .62, 70)
    out = rgb.astype(np.float32)
    out = out * (1 - amount[..., None]) + dark * amount[..., None]
    return np.uint8(np.clip(out, 0, 255))

