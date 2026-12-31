#!/usr/bin/env python3
"""svZeroD 零维血流动力学仿真演示脚本.

从本地克隆的 SimVascular/svZeroDSolver 仓库测试案例中选取含 RCR 边界条件的搏动流模型，
调用 svzerod.simulate() 计算各血管段压力 (mmHg) 与流量 (cm^3/s)，
绘制时间波形并保存到 demos/outputs/svzerod_demo.png。
"""
from __future__ import annotations

import json
import os
from pathlib import Path

os.environ.setdefault("PYTHONUTF8", "1")

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import svzerod

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

CGS_TO_MMHG = 1333.22


def pick_rcr_case(cases_dir: Path) -> Path:
    candidates = sorted(cases_dir.glob("*.json"))
    if not candidates:
        raise FileNotFoundError(f"未在 {cases_dir} 找到 JSON 测试用例。")
    preferred = [
        p for p in candidates
        if "pulsatile" in p.name.lower() and "rcr" in p.name.lower()
    ]
    if preferred:
        return preferred[0]
    rcr = [p for p in candidates if "rcr" in p.name.lower()]
    if rcr:
        return rcr[0]
    return candidates[0]


def main() -> None:
    lab_root = Path(__file__).resolve().parents[1]
    cases_dir = lab_root / "repos" / "02_hemodynamics_biomech" / "svZeroDSolver" / "tests" / "cases"
    out_png = lab_root / "demos" / "outputs" / "svzerod_demo.png"
    out_png.parent.mkdir(parents=True, exist_ok=True)

    case_path = pick_rcr_case(cases_dir)
    print(f"选用病例模型: {case_path.name}")

    # Run simulation; svzerod.simulate accepts a JSON file path or dict
    result = svzerod.simulate(str(case_path))
    print(f"返回类型: {type(result)}")

    fig, (ax_p, ax_q) = plt.subplots(2, 1, figsize=(10, 6.8), dpi=150, sharex=True)

    # Support DataFrame return (standard svzerod >= 2.0) or dict return
    if hasattr(result, "columns"):
        print("列名:", list(result.columns))
        times = np.sort(result["time"].unique()) if "time" in result.columns else None
        names = list(result["name"].unique()) if "name" in result.columns else []
        print("血管段数量:", len(names), "示例:", names[:5])

        # Plot up to 3 representative entries (e.g., inlet, mid, outlet)
        pick = names if len(names) <= 3 else [names[0], names[len(names) // 2], names[-1]]
        for seg_name in pick:
            sub = result[result["name"] == seg_name].sort_values("time")
            t = sub["time"].to_numpy()
            if "pressure_in" in sub.columns:
                ax_p.plot(t, sub["pressure_in"].to_numpy() / CGS_TO_MMHG, label=f"{seg_name} (入口压力)")
            elif "pressure_out" in sub.columns:
                ax_p.plot(t, sub["pressure_out"].to_numpy() / CGS_TO_MMHG, label=f"{seg_name} (出口压力)")
            if "flow_in" in sub.columns:
                ax_q.plot(t, sub["flow_in"].to_numpy(), label=f"{seg_name} (入口流量)")
            elif "flow_out" in sub.columns:
                ax_q.plot(t, sub["flow_out"].to_numpy(), label=f"{seg_name} (出口流量)")
    elif isinstance(result, dict):
        # Fallback for dict format {"time": ..., "pressure": {...}, "flow": {...}}
        t = np.asarray(result.get("time", []))
        if "pressure" in result and isinstance(result["pressure"], dict):
            for k, v in list(result["pressure"].items())[:3]:
                ax_p.plot(t, np.asarray(v) / CGS_TO_MMHG, label=f"{k}")
        if "flow" in result and isinstance(result["flow"], dict):
            for k, v in list(result["flow"].items())[:3]:
                ax_q.plot(t, np.asarray(v), label=f"{k}")
    else:
        raise TypeError(f"无法识别的 svzerod.simulate 返回类型: {type(result)}")

    ax_p.set_ylabel("压力 (mmHg)")
    ax_p.set_title(f"svZeroD 零维血流动力学搏动流仿真：{case_path.name}")
    ax_p.grid(True, linestyle=":", alpha=0.5)
    ax_p.legend(loc="best", fontsize=8.5)

    ax_q.set_xlabel("时间 (s)")
    ax_q.set_ylabel("流量 (cm³/s)")
    ax_q.grid(True, linestyle=":", alpha=0.5)
    ax_q.legend(loc="best", fontsize=8.5)

    fig.tight_layout()
    fig.savefig(str(out_png))
    plt.close(fig)
    print(f"已保存波形图: {out_png}")

    # Also print a brief JSON summary
    with open(case_path, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    print(f"模型包含 vessels={len(cfg.get('vessels', []))}, boundary_conditions={len(cfg.get('boundary_conditions', []))}")


if __name__ == "__main__":
    main()
