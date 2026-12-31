#!/usr/bin/env python3
"""主动脉直径与腹主动脉瘤 (AAA) 影像分析工具 (科研/教学用途，非医疗器械).

支持输入:
- 原始 CT (NIfTI .nii/.nii.gz 或 DICOM 文件夹)，自动调用 TotalSegmentator 全量分割
- 已有 TotalSegmentator 输出目录 (--seg)
- 已有主动脉二值 mask (--mask，NIfTI)

输出:
- centerline_diameters.csv
- diameter_profile.png
- mip_centerline.png
- cpr_straightened.png
- aorta_iliac.stl
- report.md
"""
from __future__ import annotations

import argparse
import os
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

# Ensure UTF-8 I/O and local TotalSegmentator weights cache before importing totalsegmentator
os.environ.setdefault("PYTHONUTF8", "1")
DEFAULT_TOTALSEG_HOME = Path(__file__).resolve().parents[2] / "models" / "totalsegmentator"
if "TOTALSEG_HOME_DIR" not in os.environ:
    os.environ["TOTALSEG_HOME_DIR"] = str(DEFAULT_TOTALSEG_HOME)

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import networkx as nx
import nibabel as nib
import numpy as np
import pandas as pd
import trimesh
from scipy import ndimage
from scipy.interpolate import splprep, splev
from skimage.measure import label as sk_label, marching_cubes, regionprops
from skimage.morphology import skeletonize

# Configure Chinese font on Windows
plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

VERTEBRA_ORDER = [
    "C1", "C2", "C3", "C4", "C5", "C6", "C7",
    "T1", "T2", "T3", "T4", "T5", "T6", "T7", "T8", "T9", "T10", "T11", "T12",
    "L1", "L2", "L3", "L4", "L5", "S1",
]
VERTEBRA_RANK = {v: i for i, v in enumerate(VERTEBRA_ORDER)}


def load_canonical_nifti(path: Path) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Load NIfTI image, reorient to closest canonical (RAS), return (data, affine, zooms)."""
    img = nib.load(str(path))
    img = nib.as_closest_canonical(img)
    data = np.asarray(img.dataobj)
    if data.ndim == 4:
        data = data[..., 0]
    affine = img.affine.copy()
    zooms = np.array(img.header.get_zooms()[:3], dtype=float)
    return data, affine, zooms


def resample_to_isotropic(
    data: np.ndarray,
    affine: np.ndarray,
    zooms: np.ndarray,
    target_spacing: float = 1.0,
    order: int = 0,
) -> Tuple[np.ndarray, np.ndarray]:
    """Resample 3D array to isotropic spacing (mm) using scipy.ndimage.zoom."""
    scale = zooms / float(target_spacing)
    if order == 0:
        resampled = ndimage.zoom(data.astype(np.float32), zoom=scale, order=0, prefilter=False)
        resampled = (resampled > 0.5)
    else:
        resampled = ndimage.zoom(data.astype(np.float32), zoom=scale, order=order)

    # Update affine to reflect actual new voxel sizes
    actual_zooms = zooms * (np.array(data.shape, dtype=float) / np.maximum(resampled.shape, 1))
    new_affine = affine.copy()
    for axis in range(3):
        col = affine[:3, axis]
        norm = np.linalg.norm(col)
        if norm > 0:
            new_affine[:3, axis] = col / norm * actual_zooms[axis]
    return resampled, new_affine


def load_ct_as_nifti(input_path: Path, outdir: Path) -> Path:
    """If input is a DICOM directory, convert it to NIfTI using SimpleITK."""
    if input_path.is_dir():
        import SimpleITK as sitk

        reader = sitk.ImageSeriesReader()
        series_ids = reader.GetGDCMSeriesIDs(str(input_path))
        if not series_ids:
            raise FileNotFoundError(f"在目录中未找到 DICOM 序列: {input_path}")
        # Choose the series with the most slices
        best_files: List[str] = []
        for sid in series_ids:
            files = reader.GetGDCMSeriesFileNames(str(input_path), sid)
            if len(files) > len(best_files):
                best_files = list(files)
        reader.SetFileNames(best_files)
        img = reader.Execute()
        out_nii = outdir / "input_ct.nii.gz"
        sitk.WriteImage(img, str(out_nii))
        return out_nii
    return input_path


def clean_binary_mask(mask: np.ndarray, keep_largest: bool = True) -> np.ndarray:
    """Keep largest 3D connected component (optional) and fill internal holes."""
    m = mask.astype(bool)
    if not np.any(m):
        return m
    if keep_largest:
        lbl = sk_label(m, connectivity=3)
        counts = np.bincount(lbl.ravel())
        counts[0] = 0
        largest = int(np.argmax(counts))
        m = (lbl == largest)
    m = ndimage.binary_fill_holes(m)
    return m


def _farthest_node_dijkstra(graph: nx.Graph, start: int) -> Tuple[int, float, Dict[int, float]]:
    dists = nx.single_source_dijkstra_path_length(graph, start, weight="weight")
    far = max(dists.items(), key=lambda kv: kv[1])
    return far[0], far[1], dists


def extract_centerline(
    mask_iso: np.ndarray,
    spacing_mm: float = 1.0,
    trim_end_mm: float = 5.0,
    smooth_factor: Optional[float] = None,
) -> np.ndarray:
    """Extract 1 mm resampled smooth centerline in voxel coordinates (isotropic grid).

    Steps:
    1. 3D skeletonize
    2. Build 26-connected weighted graph
    3. Largest connected component -> double Dijkstra longest geodesic path
    4. Smooth B-spline fit -> resample at 1 mm arc length -> trim ends by trim_end_mm
    """
    skel = skeletonize(mask_iso.astype(np.uint8) > 0)
    coords = np.argwhere(skel)
    if len(coords) < 5:
        raise ValueError(f"骨架体素数量过少 ({len(coords)})，无法提取有效中心线。")

    coord_to_idx = {tuple(c): i for i, c in enumerate(coords)}
    g = nx.Graph()
    g.add_nodes_from(range(len(coords)))

    # Half-neighborhood offsets for undirected 26-connectivity
    offsets = []
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for dz in (-1, 0, 1):
                if (dx, dy, dz) > (0, 0, 0):
                    offsets.append((dx, dy, dz, float(np.sqrt(dx * dx + dy * dy + dz * dz) * spacing_mm)))

    for i, (x, y, z) in enumerate(coords):
        for dx, dy, dz, w in offsets:
            j = coord_to_idx.get((int(x + dx), int(y + dy), int(z + dz)))
            if j is not None:
                g.add_edge(i, j, weight=w)

    # Largest connected component
    components = list(nx.connected_components(g))
    largest_comp = max(components, key=len)
    sub = g.subgraph(largest_comp).copy()
    if len(sub) < 5:
        raise ValueError(f"骨架最大连通分量过小 ({len(sub)})。")

    # Double Dijkstra for longest geodesic path
    seed = next(iter(sub.nodes()))
    end_a, _, _ = _farthest_node_dijkstra(sub, seed)
    end_b, _, _ = _farthest_node_dijkstra(sub, end_a)
    path_idx = nx.shortest_path(sub, end_a, end_b, weight="weight")
    path = coords[path_idx].astype(float)

    # Order from inferior (low z) to superior (high z) if endpoints differ notably in z
    if path[-1, 2] < path[0, 2]:
        path = path[::-1].copy()

    if len(path) < 6:
        raise ValueError(f"中心线路径点过少 ({len(path)})。")

    # Compute cumulative arc length
    seg_len = np.linalg.norm(np.diff(path, axis=0), axis=1) * spacing_mm
    arc = np.concatenate([[0.0], np.cumsum(seg_len)])
    total_len = float(arc[-1])
    if total_len <= 2.0 * trim_end_mm + 2.0:
        # Very short vessel segment; avoid trimming everything away
        trim_end_mm = max(0.0, total_len * 0.05)

    # Smooth B-spline parameterization
    u_norm = arc / total_len
    k = min(3, len(path) - 1)
    if smooth_factor is None:
        # Mild smoothing proportional to number of points so voxel staircasing is suppressed
        smooth_factor = float(len(path)) * 1.5

    tck, _ = splprep([path[:, 0], path[:, 1], path[:, 2]], u=u_norm, s=smooth_factor, k=k)
    dense_u = np.linspace(0.0, 1.0, max(500, int(total_len * 5)))
    dense_pts = np.vstack(splev(dense_u, tck)).T
    dense_seg = np.linalg.norm(np.diff(dense_pts, axis=0), axis=1) * spacing_mm
    dense_arc = np.concatenate([[0.0], np.cumsum(dense_seg)])
    dense_total = float(dense_arc[-1])

    # Trim ends and resample every 1.0 mm
    start_s = trim_end_mm
    end_s = dense_total - trim_end_mm
    if end_s <= start_s + 1.0:
        start_s, end_s = 0.0, dense_total
    sample_s = np.arange(start_s, end_s + 1e-6, 1.0)
    cl = np.column_stack([np.interp(sample_s, dense_arc, dense_pts[:, d]) for d in range(3)])
    return cl


def _orthonormal_frame(tangents: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """Compute smooth perpendicular orthonormal basis (u, v) along curve tangents."""
    n = len(tangents)
    us = np.zeros_like(tangents)
    vs = np.zeros_like(tangents)
    # Use initial reference axis roughly anterior-posterior or left-right
    ref = np.array([1.0, 0.0, 0.0])
    if abs(np.dot(tangents[0], ref)) > 0.85:
        ref = np.array([0.0, 1.0, 0.0])
    u = ref - np.dot(ref, tangents[0]) * tangents[0]
    u /= np.linalg.norm(u)
    v = np.cross(tangents[0], u)
    v /= np.linalg.norm(v)
    us[0], vs[0] = u, v

    # Parallel transport frame to avoid abrupt flips
    for i in range(1, n):
        t = tangents[i]
        u_proj = us[i - 1] - np.dot(us[i - 1], t) * t
        norm_u = np.linalg.norm(u_proj)
        if norm_u < 1e-6:
            alt = np.array([1.0, 0.0, 0.0]) if abs(t[0]) < 0.85 else np.array([0.0, 1.0, 0.0])
            u_proj = alt - np.dot(alt, t) * t
            norm_u = np.linalg.norm(u_proj)
        u_cur = u_proj / norm_u
        v_cur = np.cross(t, u_cur)
        v_cur /= np.linalg.norm(v_cur)
        us[i], vs[i] = u_cur, v_cur
    return us, vs


def measure_cross_sections(
    mask_iso: np.ndarray,
    centerline: np.ndarray,
    ct_iso: Optional[np.ndarray] = None,
    plane_size_mm: float = 80.0,
    plane_step_mm: float = 0.5,
) -> Tuple[pd.DataFrame, Optional[np.ndarray], np.ndarray]:
    """Sample orthogonal 80x80 mm cross-sections at 0.5 mm step along centerline.

    Returns (df_measurements, cpr_image_or_None, tangents).
    """
    # Derivative -> unit tangents
    deriv = np.gradient(centerline, axis=0)
    norms = np.linalg.norm(deriv, axis=1, keepdims=True)
    norms = np.maximum(norms, 1e-8)
    tangents = deriv / norms
    us, vs = _orthonormal_frame(tangents)

    half = plane_size_mm / 2.0
    grid_1d = np.arange(-half, half + plane_step_mm * 0.5, plane_step_mm)
    uu, vv = np.meshgrid(grid_1d, grid_1d, indexing="ij")
    center_idx = len(grid_1d) // 2
    pixel_area = plane_step_mm * plane_step_mm

    # Prepare mask float for interpolation
    mask_f = mask_iso.astype(np.float32)

    rows = []
    cpr_rows = [] if ct_iso is not None else None
    cpr_1d = np.arange(-half, half + plane_step_mm * 0.5, plane_step_mm)

    for i, (pt, u_vec, v_vec) in enumerate(zip(centerline, us, vs)):
        sample_coords = (
            pt[:, None, None]
            + u_vec[:, None, None] * uu[None, :, :]
            + v_vec[:, None, None] * vv[None, :, :]
        )
        slice_vals = ndimage.map_coordinates(
            mask_f, sample_coords, order=1, mode="constant", cval=0.0
        )
        bw = slice_vals > 0.5

        if np.any(bw):
            lbl = sk_label(bw, connectivity=2)
            target_lbl = int(lbl[center_idx, center_idx])
            if target_lbl == 0:
                # Pick connected component closest to the center pixel
                comp_coords = np.argwhere(lbl > 0)
                d2 = (comp_coords[:, 0] - center_idx) ** 2 + (comp_coords[:, 1] - center_idx) ** 2
                nearest = comp_coords[int(np.argmin(d2))]
                target_lbl = int(lbl[nearest[0], nearest[1]])
            comp = (lbl == target_lbl)
            area_mm2 = float(np.sum(comp)) * pixel_area
            d_eq = float(2.0 * np.sqrt(area_mm2 / np.pi))
            props = regionprops(comp.astype(np.uint8))
            if props:
                d_major = float(props[0].axis_major_length) * plane_step_mm
                d_minor = float(props[0].axis_minor_length) * plane_step_mm
            else:
                d_major = d_minor = d_eq
        else:
            area_mm2 = 0.0
            d_eq = d_major = d_minor = 0.0

        rows.append({
            "arc_mm": float(i),
            "xi": float(pt[0]),
            "yi": float(pt[1]),
            "zi": float(pt[2]),
            "D_eq": d_eq,
            "D_major": d_major,
            "D_minor": d_minor,
            "area": area_mm2,
        })

        if cpr_rows is not None and ct_iso is not None:
            # Straightened CPR along u direction ±40 mm
            line_coords = pt[:, None] + u_vec[:, None] * cpr_1d[None, :]
            cpr_line = ndimage.map_coordinates(
                ct_iso, line_coords, order=1, mode="constant", cval=-1024.0
            )
            cpr_rows.append(cpr_line)

    df = pd.DataFrame(rows)
    cpr = np.vstack(cpr_rows) if cpr_rows is not None else None
    return df, cpr, tangents


def annotate_anatomical_levels(
    df: pd.DataFrame,
    seg_dir: Optional[Path],
    iso_affine: np.ndarray,
) -> Tuple[pd.DataFrame, Dict[str, Optional[float]]]:
    """Attach physical RAS coords, vertebra level, and aortic region."""
    pts_ijk = df[["xi", "yi", "zi"]].to_numpy()
    pts_xyz = nib.affines.apply_affine(iso_affine, pts_ijk)
    df["x"] = pts_xyz[:, 0]
    df["y"] = pts_xyz[:, 1]
    df["z"] = pts_xyz[:, 2]

    info: Dict[str, Optional[float]] = {
        "renal_z": None,
        "t12_top_z": None,
    }

    if seg_dir is None or not seg_dir.exists():
        df["vertebra"] = "未知"
        df["region"] = "未知"
        return df, info

    # Load vertebrae z ranges in physical RAS coordinates
    vert_ranges: List[Tuple[str, float, float]] = []
    for p in seg_dir.glob("vertebrae_*.nii*"):
        m = re.match(r"vertebrae_([CTLS]\d+)\.nii", p.name)
        if not m:
            continue
        vname = m.group(1)
        data, aff, _ = load_canonical_nifti(p)
        idx = np.argwhere(data > 0)
        if len(idx) == 0:
            continue
        zs = nib.affines.apply_affine(aff, idx)[:, 2]
        zmin, zmax = float(zs.min()), float(zs.max())
        vert_ranges.append((vname, zmin, zmax))
        if vname == "T12":
            info["t12_top_z"] = zmax

    vert_ranges.sort(key=lambda t: VERTEBRA_RANK.get(t[0], 999))

    # Renal centroids
    kidney_zs = []
    for kname in ("kidney_left.nii.gz", "kidney_right.nii.gz"):
        kp = seg_dir / kname
        if kp.exists():
            kdata, kaff, _ = load_canonical_nifti(kp)
            kidx = np.argwhere(kdata > 0)
            if len(kidx) > 0:
                centroid_ijk = kidx.mean(axis=0)
                centroid_xyz = nib.affines.apply_affine(kaff, centroid_ijk)
                kidney_zs.append(float(centroid_xyz[2]))
    if kidney_zs:
        info["renal_z"] = float(np.mean(kidney_zs))

    vertebrae_col: List[str] = []
    region_col: List[str] = []
    renal_z = info["renal_z"]
    t12_top_z = info["t12_top_z"]

    for z in df["z"].to_numpy():
        # Vertebra label: find range containing z
        v_matches = [v for v, zmin, zmax in vert_ranges if zmin <= z <= zmax]
        vertebrae_col.append("/".join(v_matches) if v_matches else "")

        if renal_z is None and t12_top_z is None:
            region_col.append("未知")
        elif renal_z is not None and z < renal_z:
            region_col.append("肾下（近似）")
        elif t12_top_z is not None and z <= t12_top_z:
            region_col.append("内脏/肾上段（近似）")
        elif t12_top_z is not None and z > t12_top_z:
            region_col.append("胸主动脉")
        else:
            region_col.append("肾上/胸主动脉（近似）")

    df["vertebra"] = vertebrae_col
    df["region"] = region_col
    return df, info


def export_stl(mask_iso: np.ndarray, iso_affine: np.ndarray, out_path: Path) -> None:
    """Export 3D surface mesh as STL in physical mm coordinates."""
    if not np.any(mask_iso):
        return
    # Pad by 1 voxel so marching_cubes closes caps at volume borders
    padded = np.pad(mask_iso.astype(np.uint8), 1, mode="constant", constant_values=0)
    verts_ijk, faces, _, _ = marching_cubes(padded, level=0.5)
    verts_ijk = verts_ijk - 1.0
    verts_mm = nib.affines.apply_affine(iso_affine, verts_ijk)
    mesh = trimesh.Trimesh(vertices=verts_mm, faces=faces, process=True)
    # Fix normals if inverted due to affine handedness
    if mesh.volume < 0:
        mesh.invert()
    mesh.export(str(out_path))


def plot_diameter_profile(df: pd.DataFrame, out_path: Path, sex: str = "male") -> None:
    """Plot equivalent, major, and minor diameters along centerline arc length."""
    fig, ax = plt.subplots(figsize=(11, 5.2), dpi=150)
    arc = df["arc_mm"].to_numpy()
    ax.plot(arc, df["D_eq"], label="等效直径 D_eq", color="#d62728", linewidth=2.2)
    ax.fill_between(arc, df["D_minor"], df["D_major"], color="#ff9896", alpha=0.35, label="短轴 ~ 长轴范围")

    # Reference threshold lines
    ax.axhline(30, color="#2ca02c", linestyle="--", linewidth=1.2, alpha=0.85, label="30 mm (AAA 定义参考)")
    ax.axhline(50, color="#ff7f0e", linestyle="--", linewidth=1.2, alpha=0.85, label="50 mm (女性择期修复阈值)")
    ax.axhline(55, color="#9467bd", linestyle="--", linewidth=1.2, alpha=0.85, label="55 mm (男性择期修复阈值)")

    # Mark maximum
    idx_max = int(df["D_eq"].idxmax())
    max_arc = float(df.loc[idx_max, "arc_mm"])
    max_d = float(df.loc[idx_max, "D_eq"])
    ax.scatter([max_arc], [max_d], color="#8b0000", zorder=5, s=55)
    ax.annotate(
        f"最大 {max_d:.1f} mm\n({max_arc:.0f} mm)",
        xy=(max_arc, max_d),
        xytext=(max_arc + 10, max_d + 3),
        fontsize=9,
        arrowprops=dict(arrowstyle="->", color="#8b0000", lw=1.0),
    )

    # Vertebra ticks along top x-axis
    if "vertebra" in df.columns:
        v_positions = []
        v_labels = []
        seen = set()
        for _, row in df.iterrows():
            v = str(row["vertebra"]).split("/")[0].strip()
            if v and v != "未知" and v not in seen:
                seen.add(v)
                sub_v = df[df["vertebra"].astype(str).str.startswith(v)]
                v_positions.append(float(sub_v["arc_mm"].mean()))
                v_labels.append(v)
        if v_positions:
            ax2 = ax.twiny()
            ax2.set_xlim(ax.get_xlim())
            ax2.set_xticks(v_positions)
            ax2.set_xticklabels(v_labels, fontsize=8, rotation=45)
            ax2.set_xlabel("对应椎体平面 (近似)")

    ax.set_xlabel("中心线弧长 (mm，由下向上)")
    ax.set_ylabel("直径 (mm)")
    ax.set_title(f"主动脉直径沿中心线分布曲线（参考性别: {'男' if sex == 'male' else '女'}）")
    ax.grid(True, linestyle=":", alpha=0.5)
    ax.legend(loc="upper left", fontsize=8.5)
    ymax = max(62.0, float(df["D_major"].max()) + 10.0)
    ax.set_ylim(0, ymax)
    fig.tight_layout()
    fig.savefig(str(out_path))
    plt.close(fig)


def plot_mip_centerline(
    ct_iso: Optional[np.ndarray],
    mask_iso: np.ndarray,
    df: pd.DataFrame,
    out_path: Path,
) -> None:
    """Coronal MIP (-100..600 HU) overlaid with aorta contour, centerline, and max point."""
    fig, ax = plt.subplots(figsize=(6.5, 9), dpi=150)
    if ct_iso is not None:
        mip = np.max(ct_iso, axis=1)  # coronal MIP along AP (y) in RAS -> shape (X, Z)
        mip_disp = np.clip(mip.T, -100, 600)
        ax.imshow(mip_disp, cmap="gray", origin="lower", aspect="equal", vmin=-100, vmax=600)
    else:
        bg = np.max(mask_iso.astype(np.float32), axis=1).T
        ax.imshow(bg, cmap="gray", origin="lower", aspect="equal")

    # Mask projection contour
    mask_proj = np.max(mask_iso.astype(np.float32), axis=1).T
    if np.any(mask_proj > 0):
        ax.contour(mask_proj, levels=[0.5], colors=["#00e5ff"], linewidths=0.9, alpha=0.9)

    # Centerline overlay
    ax.plot(df["xi"], df["zi"], color="#ffeb3b", linewidth=1.6, label="中心线")
    idx_max = int(df["D_eq"].idxmax())
    mx, mz = float(df.loc[idx_max, "xi"]), float(df.loc[idx_max, "zi"])
    md = float(df.loc[idx_max, "D_eq"])
    ax.scatter([mx], [mz], color="#ff1744", s=70, zorder=6, label=f"最大直径 {md:.1f} mm")

    ax.set_title("冠状位 MIP 与主动脉中心线叠加（窗位 -100 ~ 600 HU）")
    ax.set_xlabel("X (左→右, mm)")
    ax.set_ylabel("Z (下→上, mm)")
    ax.legend(loc="upper right", fontsize=8.5)
    fig.tight_layout()
    fig.savefig(str(out_path))
    plt.close(fig)


def plot_cpr(cpr: Optional[np.ndarray], df: pd.DataFrame, out_path: Path) -> None:
    """Save straightened curved planar reformation (CPR) image."""
    fig, ax = plt.subplots(figsize=(5.5, 9), dpi=150)
    if cpr is not None:
        cpr_disp = np.clip(cpr, -100, 600)
        extent = [-40, 40, float(df["arc_mm"].min()), float(df["arc_mm"].max())]
        ax.imshow(cpr_disp, cmap="gray", origin="lower", aspect="auto", vmin=-100, vmax=600, extent=extent)
        ax.axvline(0, color="#ffeb3b", linestyle="--", linewidth=0.9, alpha=0.8)
        idx_max = int(df["D_eq"].idxmax())
        max_arc = float(df.loc[idx_max, "arc_mm"])
        ax.axhline(max_arc, color="#ff1744", linestyle=":", linewidth=1.2)
        ax.set_title("拉直曲面重建 (Straightened CPR, -100~600 HU)")
        ax.set_xlabel("距中心线横向距离 (mm)")
        ax.set_ylabel("中心线弧长 (mm)")
    else:
        ax.text(0.5, 0.5, "未提供 CT 影像，\n无法生成 CPR。", ha="center", va="center", fontsize=12)
        ax.set_axis_off()
    fig.tight_layout()
    fig.savefig(str(out_path))
    plt.close(fig)


def write_report(
    df: pd.DataFrame,
    info: Dict[str, Optional[float]],
    out_path: Path,
    sex: str,
    input_desc: str,
    mode_desc: str,
) -> None:
    """Write Chinese Markdown summary report with clinical thresholds & disclaimers."""
    idx_max = int(df["D_eq"].idxmax())
    row_max = df.loc[idx_max]
    max_d = float(row_max["D_eq"])
    max_major = float(row_max["D_major"])
    max_minor = float(row_max["D_minor"])
    max_arc = float(row_max["arc_mm"])
    max_vert = row_max["vertebra"] or "未标注"
    max_region = row_max["region"]

    infrarenal_df = df[df["region"].astype(str).str.contains("肾下")]
    if len(infrarenal_df) > 0:
        idx_inf = int(infrarenal_df["D_eq"].idxmax())
        inf_row = df.loc[idx_inf]
        inf_max = float(inf_row["D_eq"])
        inf_major = float(inf_row["D_major"])
        inf_minor = float(inf_row["D_minor"])
        inf_vert = inf_row["vertebra"] or "未标注"
        inf_summary = (
            f"- **肾下段最大等效直径**：{inf_max:.1f} mm（长轴 {inf_major:.1f} mm / 短轴 {inf_minor:.1f} mm，"
            f"弧长 {float(inf_row['arc_mm']):.0f} mm，椎体平面：{inf_vert}）"
        )
        repair_thresh = 50.0 if sex == "female" else 55.0
        sex_cn = "女" if sex == "female" else "男"
        hints = []
        if inf_max >= 30.0:
            hints.append("- 肾下段直径 **≥ 30 mm**：符合腹主动脉瘤（AAA）影像学定义，建议结合临床随访与 CTA 复核。")
        else:
            hints.append("- 肾下段最大直径 **< 30 mm**：未达到 AAA（≥ 30 mm）影像学定义阈值。")
        if inf_max >= repair_thresh:
            hints.append(
                f"- 肾下段直径 **≥ {repair_thresh:.0f} mm（{sex_cn}）**：达到 ESVS 2024 指南建议的择期修复参考阈值，请由血管外科专科综合评估。"
            )
    else:
        inf_summary = "- **肾下段最大等效直径**：未能自动识别肾下段（可能未包含肾脏/椎体或使用 `--mask` 模式）。"
        hints = ["- 由于缺少肾下段解剖参考，无法自动评估 AAA 定义及 ESVS 2024 择期修复参考阈值。"]

    lines = [
        "# 主动脉直径自动分析报告",
        "",
        f"- **输入来源**：`{input_desc}`",
        f"- **运行模式**：{mode_desc}",
        f"- **参考性别**：{'女（阈值 50 mm）' if sex == 'female' else '男（阈值 55 mm）'}",
        f"- **中心线分析长度**：{float(df['arc_mm'].max()):.0f} mm（采样点数：{len(df)}，间隔 1 mm）",
        "",
        "## 主要测量结果",
        "",
        f"- **全程最大等效直径**：**{max_d:.1f} mm**（长轴 {max_major:.1f} mm / 短轴 {max_minor:.1f} mm，截面积 {float(row_max['area']):.1f} mm²）",
        f"- **最大直径位置**：中心线弧长 {max_arc:.0f} mm，椎体平面：{max_vert}，节段：{max_region}",
        inf_summary,
        "",
        "## 临床参考提示",
        "",
        *hints,
        "",
        "## 生成文件",
        "",
        "- `centerline_diameters.csv`：逐毫米中心线坐标、等效直径、长短轴、截面积、椎体平面与节段。",
        "- `diameter_profile.png`：主动脉直径随弧长变化曲线及阈值参考线。",
        "- `mip_centerline.png`：冠状位 MIP 与中心线叠加图。",
        "- `cpr_straightened.png`：沿中心线拉直的曲面重建（CPR）图。",
        "- `aorta_iliac.stl`：主动脉（含髂动脉，若存在）三维表面网格模型（物理 mm 坐标）。",
        "",
        "## 重要免责声明",
        "",
        "> 1. 本工具**仅供科研与教学用途，不是医疗器械**，不能替代影像科诊断报告或临床决策。",
        "> 2. TotalSegmentator 的 `aorta` 标签在存在附壁血栓（ILT）或夹层时**可能仅覆盖增强管腔**，从而**低估真实血管外径**。",
        "> 3. 肾动脉平面与主动脉节段划分基于肾脏质心与椎体范围近似估算。",
        "> 4. **所有直径与解剖位置必须由医生在原始 CTA 多平面重建图像上人工复核。**",
        "",
    ]
    out_path.write_text("\n".join(lines), encoding="utf-8")


def analyze_aorta(
    input_path: Optional[Path],
    outdir: Path,
    seg_dir: Optional[Path] = None,
    mask_path: Optional[Path] = None,
    fast: bool = False,
    device: str = "gpu",
    sex: str = "male",
) -> Path:
    outdir.mkdir(parents=True, exist_ok=True)
    ct_nii_path: Optional[Path] = None
    mode_desc = ""

    if input_path is not None:
        ct_nii_path = load_ct_as_nifti(input_path, outdir)

    if mask_path is not None:
        aorta_path = mask_path
        seg_dir_used = None
        mode_desc = f"外部主动脉 mask (`{mask_path.name}`)"
    elif seg_dir is not None:
        aorta_path = seg_dir / "aorta.nii.gz"
        if not aorta_path.exists():
            alt = seg_dir / "aorta.nii"
            if alt.exists():
                aorta_path = alt
            else:
                raise FileNotFoundError(f"在 {seg_dir} 中未找到 aorta.nii.gz")
        seg_dir_used = seg_dir
        mode_desc = f"复用 TotalSegmentator 分割 (`{seg_dir}`)"
    else:
        if ct_nii_path is None:
            raise ValueError("必须提供 -i <ct> 或 --mask <aorta_mask>。")
        seg_dir_used = outdir / "seg"
        seg_dir_used.mkdir(parents=True, exist_ok=True)
        from totalsegmentator.python_api import totalsegmentator

        totalsegmentator(
            input=str(ct_nii_path),
            output=str(seg_dir_used),
            task="total",
            fast=fast,
            device=device,
            nr_thr_resamp=1,
            nr_thr_saving=1,
        )
        aorta_path = seg_dir_used / "aorta.nii.gz"
        mode_desc = f"TotalSegmentator 自动分割 (fast={fast}, device={device})"

    # Load aorta mask & resample to 1 mm isotropic
    aorta_data, aorta_aff, aorta_zooms = load_canonical_nifti(aorta_path)
    if not np.any(aorta_data > 0):
        raise ValueError(f"主动脉 mask 为空: {aorta_path}")
    aorta_iso, iso_aff = resample_to_isotropic(aorta_data > 0, aorta_aff, aorta_zooms, target_spacing=1.0, order=0)
    aorta_iso = clean_binary_mask(aorta_iso, keep_largest=True)

    # Optionally merge iliac arteries for STL export
    stl_mask = aorta_iso.copy()
    if seg_dir_used is not None:
        for iliac_name in ("iliac_artery_left.nii.gz", "iliac_artery_right.nii.gz"):
            ip = seg_dir_used / iliac_name
            if ip.exists():
                idata, iaff, izooms = load_canonical_nifti(ip)
                if np.any(idata > 0):
                    i_iso, _ = resample_to_isotropic(idata > 0, iaff, izooms, target_spacing=1.0, order=0)
                    if i_iso.shape == stl_mask.shape:
                        stl_mask = stl_mask | i_iso

    # Load CT & resample onto the exact same isotropic grid (if provided)
    ct_iso: Optional[np.ndarray] = None
    if ct_nii_path is not None and ct_nii_path.exists():
        ct_data, ct_aff, ct_zooms = load_canonical_nifti(ct_nii_path)
        ct_iso, _ = resample_to_isotropic(ct_data, ct_aff, ct_zooms, target_spacing=1.0, order=1)
        if ct_iso.shape != aorta_iso.shape:
            # Align shape safely using zoom
            factors = np.array(aorta_iso.shape, dtype=float) / np.array(ct_iso.shape, dtype=float)
            ct_iso = ndimage.zoom(ct_iso, zoom=factors, order=1)

    centerline = extract_centerline(aorta_iso, spacing_mm=1.0, trim_end_mm=5.0)
    df, cpr, _ = measure_cross_sections(aorta_iso, centerline, ct_iso=ct_iso, plane_size_mm=80.0, plane_step_mm=0.5)
    df, info = annotate_anatomical_levels(df, seg_dir_used, iso_aff)

    # Save outputs
    csv_cols = ["arc_mm", "x", "y", "z", "D_eq", "D_major", "D_minor", "area", "vertebra", "region"]
    df[csv_cols].to_csv(outdir / "centerline_diameters.csv", index=False, encoding="utf-8-sig")
    plot_diameter_profile(df, outdir / "diameter_profile.png", sex=sex)
    plot_mip_centerline(ct_iso, aorta_iso, df, outdir / "mip_centerline.png")
    plot_cpr(cpr, df, outdir / "cpr_straightened.png")
    export_stl(stl_mask, iso_aff, outdir / "aorta_iliac.stl")
    write_report(
        df,
        info,
        outdir / "report.md",
        sex=sex,
        input_desc=str(input_path if input_path is not None else mask_path),
        mode_desc=mode_desc,
    )
    return outdir / "report.md"


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="主动脉直径与 AAA 自动分析工具（科研/教学用途）")
    p.add_argument("-i", "--input", type=Path, default=None, help="输入 CT 文件 (.nii/.nii.gz) 或 DICOM 文件夹")
    p.add_argument("-o", "--output", type=Path, required=True, help="输出目录")
    p.add_argument("--seg", type=Path, default=None, help="已有 TotalSegmentator 输出目录")
    p.add_argument("--mask", type=Path, default=None, help="已有主动脉二值 mask (.nii/.nii.gz)")
    p.add_argument("--fast", action="store_true", help="使用 TotalSegmentator --fast 模式")
    p.add_argument("--device", choices=["gpu", "cpu"], default="gpu", help="推理设备 (默认 gpu)")
    p.add_argument("--sex", choices=["male", "female"], default="male", help="参考性别，用于择期修复阈值提示")
    return p.parse_args()


if __name__ == "__main__":
    args = parse_args()
    report = analyze_aorta(
        input_path=args.input,
        outdir=args.output,
        seg_dir=args.seg,
        mask_path=args.mask,
        fast=args.fast,
        device=args.device,
        sex=args.sex,
    )
    print(f"分析完成，报告已生成: {report}")
