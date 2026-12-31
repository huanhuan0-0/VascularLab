# 主动脉直径自动分析报告

- **输入来源**：`d:\AI Playhome\2026-12-31\VascularLab\data\samples\example_ct.nii.gz`
- **运行模式**：复用 TotalSegmentator 分割 (`d:\AI Playhome\2026-12-31\VascularLab\demos\outputs\totalseg_example`)
- **参考性别**：男（阈值 55 mm）
- **中心线分析长度**：146 mm（采样点数：147，间隔 1 mm）

## 主要测量结果

- **全程最大等效直径**：**25.4 mm**（长轴 27.7 mm / 短轴 23.7 mm，截面积 505.0 mm²）
- **最大直径位置**：中心线弧长 142 mm，椎体平面：T12，节段：内脏/肾上段（近似）
- **肾下段最大等效直径**：19.6 mm（长轴 21.1 mm / 短轴 18.5 mm，弧长 40 mm，椎体平面：L2/L3）

## 临床参考提示

- 肾下段最大直径 **< 30 mm**：未达到 AAA（≥ 30 mm）影像学定义阈值。

## 生成文件

- `centerline_diameters.csv`：逐毫米中心线坐标、等效直径、长短轴、截面积、椎体平面与节段。
- `diameter_profile.png`：主动脉直径随弧长变化曲线及阈值参考线。
- `mip_centerline.png`：冠状位 MIP 与中心线叠加图。
- `cpr_straightened.png`：沿中心线拉直的曲面重建（CPR）图。
- `aorta_iliac.stl`：主动脉（含髂动脉，若存在）三维表面网格模型（物理 mm 坐标）。

## 重要免责声明

> 1. 本工具**仅供科研与教学用途，不是医疗器械**，不能替代影像科诊断报告或临床决策。
> 2. TotalSegmentator 的 `aorta` 标签在存在附壁血栓（ILT）或夹层时**可能仅覆盖增强管腔**，从而**低估真实血管外径**。
> 3. 肾动脉平面与主动脉节段划分基于肾脏质心与椎体范围近似估算。
> 4. **所有直径与解剖位置必须由医生在原始 CTA 多平面重建图像上人工复核。**
