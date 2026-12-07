"""Compare rendered foreground in screen coordinates, not canvas rectangles.

Background subtraction uses a second, frozen screenshot with just the target hidden. It works with
transparent WebGL, 2D, SVG and DOM effects; it does not assume white/black backgrounds or a solid object.
No registration, cropping-to-fit or rescaling is performed before scoring: those hide size/position bugs.
"""
from __future__ import annotations

import cv2
import numpy as np


def decode(data: bytes) -> np.ndarray:
    image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("Invalid screenshot")
    return image


def foreground(image: np.ndarray, background: np.ndarray, threshold: int = 4, roi: dict | None = None) -> np.ndarray:
    if image.shape != background.shape:
        raise ValueError("Screenshot/background dimensions differ")
    mask = (np.max(cv2.absdiff(image, background), axis=2) > threshold).astype(np.uint8)
    # An opaque canvas can have a uniform clear colour different from the page behind it. Remove
    # that border-connected matte too, otherwise the 'object box' would just be the canvas again.
    if roi:
        height, width = mask.shape
        x, y = max(0, int(roi['x'])), max(0, int(roi['y']))
        right, bottom = min(width, int(roi['x']+roi['width'])), min(height, int(roi['y']+roi['height']))
        if right-x >= 4 and bottom-y >= 4:
            crop = image[y:bottom, x:right]
            corners = np.array([crop[0,0], crop[0,-1], crop[-1,0], crop[-1,-1]], dtype=np.int16)
            if np.max(corners.max(axis=0)-corners.min(axis=0)) <= threshold:
                matte = np.median(corners, axis=0)
                uniform = (np.max(np.abs(crop.astype(np.int16)-matte), axis=2) <= threshold).astype(np.uint8)
                _, labels = cv2.connectedComponents(uniform, 8)
                border_labels = np.unique(np.concatenate([labels[0], labels[-1], labels[:,0], labels[:,-1]]))
                background_labels = border_labels[border_labels != 0]
                mask[y:bottom, x:right][np.isin(labels, background_labels)] = 0
    _, labels, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
    keep = stats[:, cv2.CC_STAT_AREA] >= 4
    keep[0] = False
    return keep[labels].astype(np.uint8)  # one pass, not one full-screen scan per texture speck


def bounds(mask: np.ndarray) -> dict | None:
    points = cv2.findNonZero(mask)
    if points is None:
        return None
    x, y, w, h = cv2.boundingRect(points)
    return {"x": x, "y": y, "width": w, "height": h}


def ssim(a: np.ndarray, b: np.ndarray, mask: np.ndarray) -> float:
    """Luminance SSIM (11px Gaussian window), averaged only around the component, not empty page space."""
    r = bounds(mask)
    if not r:
        return 0.0
    x0,y0=max(0,r['x']-5),max(0,r['y']-5)
    x1,y1=min(a.shape[1],r['x']+r['width']+5),min(a.shape[0],r['y']+r['height']+5)
    mask=mask[y0:y1,x0:x1]
    x = cv2.cvtColor(a[y0:y1,x0:x1], cv2.COLOR_BGR2GRAY).astype(np.float64)
    y = cv2.cvtColor(b[y0:y1,x0:x1], cv2.COLOR_BGR2GRAY).astype(np.float64)
    blur = lambda z: cv2.GaussianBlur(z, (11, 11), 1.5)
    mx, my = blur(x), blur(y)
    vx, vy, cov = blur(x*x)-mx*mx, blur(y*y)-my*my, blur(x*y)-mx*my
    c1, c2 = (0.01*255)**2, (0.03*255)**2
    values = ((2*mx*my+c1)*(2*cov+c2))/((mx*mx+my*my+c1)*(vx+vy+c2))
    return float(values[mask > 0].mean()) if mask.any() else 0.0


def compare_frames(ref: bytes, ref_background: bytes, built: bytes, built_background: bytes,
                   *, allow_empty: bool = False, reference_roi: dict | None = None, built_roi: dict | None = None,
                   overlay_if_exact: bool = True) -> tuple[dict, bytes]:
    a, ab, b, bb = map(decode, (ref, ref_background, built, built_background))
    if len({i.shape for i in (a, ab, b, bb)}) != 1:
        return {"passed": False, "reason": "viewport/DPR mismatch"}, b""
    ma, mb = foreground(a, ab, roi=reference_roi), foreground(b, bb, roi=built_roi)
    ra, rb = bounds(ma), bounds(mb)
    union = np.maximum(ma, mb)
    overlap = np.minimum(ma, mb)
    if not union.any():
        # Both blank at an entrance checkpoint is meaningful only if a later frame is visibly nonblank.
        return {"passed": allow_empty, "empty": True, "reference": None, "built": None}, b""
    bbox_error = max(abs(ra[k]-rb[k]) for k in ra) if ra and rb else None
    iou = float(overlap.sum()/union.sum())
    region = cv2.dilate(union, np.ones((11, 11), np.uint8))
    # Background subtraction identifies geometry. Appearance is what the user actually sees in the
    # composite screenshot, not a reconstructed alpha layer: two invisible matte values can differ
    # behind an opaque mesh while its displayed pixels are identical.
    similarity = ssim(a, b, region)
    changed = float((np.max(cv2.absdiff(a, b), axis=2)[region > 0] > 8).mean())
    exact = bool(np.array_equal(a[region > 0], b[region > 0]))
    result = {"passed": bool(ra and rb and bbox_error <= 1 and iou >= .99 and similarity >= .995 and changed <= .01),
              "exact_pixels": exact, "reference": ra, "built": rb, "bbox_error_px": bbox_error,
              "foreground_iou": round(iou, 6), "ssim": round(similarity, 6),
              "changed_fraction": round(changed, 6), "reference_area": int(ma.sum()), "built_area": int(mb.sum())}
    if exact and not overlay_if_exact:
        return result, b""
    overlay = a.copy()
    overlay[(ma > 0) & (mb == 0)] = (255, 180, 0)
    overlay[(mb > 0) & (ma == 0)] = (255, 0, 220)
    for r, color in ((ra, (0, 220, 0)), (rb, (255, 0, 220))):
        if r:
            cv2.rectangle(overlay, (r["x"], r["y"]), (r["x"]+r["width"]-1, r["y"]+r["height"]-1), color, 1)
    ok, png = cv2.imencode('.png', overlay)
    return result, png.tobytes() if ok else b""


def compare_sequence(reference: list[dict], built: list[dict], out) -> dict:
    frames = []
    saved_failures = saved_diffs = 0
    for a, b in zip(reference, built):
        if a["ms"] != b["ms"]:
            return {"status": "failed", "reason": "Timeline checkpoints differ", "frames": []}
        result, overlay = compare_frames(a["image"], a["background"], b["image"], b["background"], allow_empty=True,
                                         reference_roi=a['dom'].get('box') if (a.get('dom') or {}).get('tag')=='canvas' else None,
                                         built_roi=b['dom'].get('box') if (b.get('dom') or {}).get('tag')=='canvas' else None,
                                         overlay_if_exact=a['ms'] in (0,500,1000,2000,4000,4500))
        result["ms"] = a["ms"]
        # DOM metrics are additional evidence, not a substitute for the image comparison.
        result["reference_dom"], result["built_dom"] = a.get("dom"), b.get("dom")
        keyframe = a['ms'] in (0,500,1000,2000,4000,4500)
        if overlay and (keyframe or not result.get('exact_pixels') and saved_diffs < 16):
            name = f'diff-{a["ms"]:05d}.png'
            (out / name).write_bytes(overlay)
            result["diff"] = name
            saved_diffs += 1
        if not result['passed'] and (keyframe or saved_failures < 8):
            for role, frame in (('reference',a),('built',b)):
                folder=out/role
                folder.mkdir(exist_ok=True)
                (folder/f'{a["ms"]:05d}.png').write_bytes(frame['image'])
                (folder/f'{a["ms"]:05d}-background.png').write_bytes(frame['background'])
            result['failure_capture_saved'] = True
            saved_failures += 1
        frames.append(result)
    visible = any(f.get("reference_area", 0) > 0 for f in frames)
    complete = len(reference) == len(built) and bool(reference)
    # Empty captures, removed targets and missing checkpoints never pass.
    passed = complete and visible and all(f["passed"] for f in frames)
    return {"status": "passed" if passed else "failed", "frames": frames,
            "exact_pixels": passed and all(f.get("empty") or f.get("exact_pixels") for f in frames),
            "reason": "" if visible else "No visible foreground; cannot verify this target"}
