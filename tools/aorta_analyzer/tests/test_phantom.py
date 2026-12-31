from pathlib import Path
import sys

import nibabel as nib
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from aorta_analyzer import analyze_aorta


def _save_anisotropic_mask(mask: np.ndarray, path: Path, spacing=(0.8, 0.8, 1.5)) -> None:
    affine = np.diag([spacing[0], spacing[1], spacing[2], 1.0])
    img = nib.Nifti1Image(mask.astype(np.uint8), affine)
    nib.save(img, str(path))


def test_straight_tube(tmp_path: Path):
    """(a) Straight tube D=20 mm with anisotropic spacing 0.8x0.8x1.5 mm."""
    spacing = (0.8, 0.8, 1.5)
    shape = (100, 100, 120)  # 80x80x180 mm
    x = np.arange(shape[0]) * spacing[0]
    y = np.arange(shape[1]) * spacing[1]
    z = np.arange(shape[2]) * spacing[2]
    xx, yy, zz = np.meshgrid(x, y, z, indexing="ij")
    r = np.sqrt((xx - 40.0) ** 2 + (yy - 40.0) ** 2)
    mask = (r <= 10.0) & (zz >= 15.0) & (zz <= 165.0)

    mask_path = tmp_path / "straight.nii.gz"
    _save_anisotropic_mask(mask, mask_path, spacing=spacing)
    outdir = tmp_path / "out_straight"
    analyze_aorta(input_path=None, outdir=outdir, mask_path=mask_path)

    df = pd.read_csv(outdir / "centerline_diameters.csv")
    med = float(df["D_eq"].median())
    assert abs(med - 20.0) <= 1.5, f"Expected ~20 mm, got {med:.2f} mm"
    assert (df["region"] == "未知").all()
    assert (outdir / "aorta_iliac.stl").stat().st_size > 0


def test_fusiform_aneurysm(tmp_path: Path):
    """(b) Straight tube D=20 mm with 50 mm fusiform bulge in the middle."""
    spacing = (0.8, 0.8, 1.5)
    shape = (120, 120, 140)  # 96x96x210 mm
    x = np.arange(shape[0]) * spacing[0]
    y = np.arange(shape[1]) * spacing[1]
    z = np.arange(shape[2]) * spacing[2]
    xx, yy, zz = np.meshgrid(x, y, z, indexing="ij")
    cx, cy, cz = 48.0, 48.0, 105.0
    # Gaussian bulge from radius 10 mm to 25 mm (diameter 20 -> 50 mm)
    rad_profile = 10.0 + 15.0 * np.exp(-0.5 * ((zz - cz) / 18.0) ** 2)
    r = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
    mask = (r <= rad_profile) & (zz >= 15.0) & (zz <= 195.0)

    mask_path = tmp_path / "aneurysm.nii.gz"
    _save_anisotropic_mask(mask, mask_path, spacing=spacing)
    outdir = tmp_path / "out_aneurysm"
    analyze_aorta(input_path=None, outdir=outdir, mask_path=mask_path)

    df = pd.read_csv(outdir / "centerline_diameters.csv")
    dmax = float(df["D_eq"].max())
    assert abs(dmax - 50.0) <= 2.0, f"Expected max ~50 mm, got {dmax:.2f} mm"


def test_curved_tube(tmp_path: Path):
    """(c) Circular arc tube (arc radius 80 mm, tube D=24 mm) with anisotropic spacing."""
    spacing = (0.8, 0.8, 1.5)
    shape = (180, 80, 120)  # 144x64x180 mm
    x = np.arange(shape[0]) * spacing[0]
    y = np.arange(shape[1]) * spacing[1]
    z = np.arange(shape[2]) * spacing[2]
    xx, yy, zz = np.meshgrid(x, y, z, indexing="ij")

    arc_r = 80.0
    tube_r = 12.0  # D=24 mm
    cx, cy, cz = 32.0, 32.0, 90.0
    # Semicircle in X-Z plane with x >= cx
    dist_arc_plane = np.sqrt((xx - cx) ** 2 + (zz - cz) ** 2)
    dist_to_curve = np.sqrt((dist_arc_plane - arc_r) ** 2 + (yy - cy) ** 2)
    mask = (dist_to_curve <= tube_r) & (xx >= cx)

    mask_path = tmp_path / "curved.nii.gz"
    _save_anisotropic_mask(mask, mask_path, spacing=spacing)
    outdir = tmp_path / "out_curved"
    analyze_aorta(input_path=None, outdir=outdir, mask_path=mask_path)

    df = pd.read_csv(outdir / "centerline_diameters.csv")
    med = float(df["D_eq"].median())
    assert abs(med - 24.0) <= 2.0, f"Expected ~24 mm, got {med:.2f} mm"
