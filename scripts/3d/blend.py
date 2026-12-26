"""Combine a base render and a translucent-mask "track" render into one image.

The track pass (solder-mask alpha < FF, see build_board.py EMONHP_MASK_ALPHA)
shows the copper tracks through the mask but washes out the board colour.
This script transfers only the high-frequency detail (the tracks) from the
track pass onto the base pass, weighted to board-blue pixels, so the board
keeps its original colour while the tracks show through like on a real board.

usage: python3 blend.py base.png tracks.png out.png [k]

k (default 1.0) scales the track strength. Needs numpy and Pillow.
"""
import sys
import numpy as np
from PIL import Image, ImageFilter

base_f, tracks_f, out_f = sys.argv[1], sys.argv[2], sys.argv[3]
k = float(sys.argv[4]) if len(sys.argv) > 4 else 1.0

base = np.asarray(Image.open(base_f).convert('RGB'), dtype=np.float32)
det = np.asarray(Image.open(tracks_f).convert('RGB'), dtype=np.float32)
if base.shape != det.shape:
    sys.exit('base and track renders differ in size')
h, w = base.shape[:2]

# blur radius scales with image size so results are resolution-independent
radius = max(3.0, w / 48.0)
blur = np.asarray(Image.fromarray(det.astype(np.uint8))
                  .filter(ImageFilter.GaussianBlur(radius)), dtype=np.float32)
ratio = np.clip(det / np.maximum(blur, 1.0), 0.5, 2.0)

# apply the detail only on board-blue pixels of the base image, so the floor,
# components, silkscreen and board-edge fringing are untouched; erode a few
# pixels at the board edge, where the track pass mixes board and floor
b, r = base[:, :, 2], base[:, :, 0]
wm = np.clip((b - r - 30.0) / 70.0, 0.0, 1.0)
mf = max(3, int(round(w / 240.0)) | 1)
wm = np.asarray(Image.fromarray((wm * 255).astype(np.uint8))
                .filter(ImageFilter.MinFilter(mf)), dtype=np.float32) / 255.0
wm = np.asarray(Image.fromarray((wm * 255).astype(np.uint8))
                .filter(ImageFilter.GaussianBlur(max(1.0, w / 600.0))),
                dtype=np.float32) / 255.0
w3 = wm[:, :, None]

out = np.clip(base * (1.0 + w3 * (ratio ** k - 1.0)), 0, 255).astype(np.uint8)
Image.fromarray(out).save(out_f)
print('wrote', out_f)
