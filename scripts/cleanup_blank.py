"""Remove blank (all-black) images from the image library."""
from PIL import Image
import numpy as np
import os, json, glob

removed = 0
for niche_dir in glob.glob("output/image_library/*"):
    if not os.path.isdir(niche_dir):
        continue
    niche = os.path.basename(niche_dir)
    blank_ids = []
    for p in glob.glob(f"{niche_dir}/*.png"):
        im = Image.open(p)
        arr = np.array(im)
        if arr.mean() == 0.0 and arr.std() == 0.0:
            fname = os.path.basename(p)
            img_id = fname.split("_")[-1].replace(".png", "")
            print(f"Blank: {fname} -> removing")
            os.remove(p)
            blank_ids.append(img_id)
            removed += 1

    meta_path = os.path.join(niche_dir, "metadata.json")
    if blank_ids and os.path.exists(meta_path):
        with open(meta_path) as f:
            meta = json.load(f)
        orig = len(meta)
        meta = [m for m in meta if m.get("id") not in blank_ids]
        with open(meta_path, "w") as f:
            json.dump(meta, f, indent=2)
        print(f"  {niche} metadata: {orig} -> {len(meta)}")

print(f"\nRemoved {removed} blank images total")
