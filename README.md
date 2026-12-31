# VascularLab —— 血管外科本地 AI 工作台

一套完全运行在您本地 Windows 电脑（已配置 **NVIDIA GeForce RTX 5060 GPU** 加速）上的血管外科医学影像与 AI 工具箱：既包含**开箱即用**的主动脉自动测量、DICOM 阅片与匿名化、血流动力学仿真、临床评分计算器与本地医学大模型，也收录了 **47 个**精选的血管外科及跨专科开源医学项目供科研与教学参考。

---

## 快速开始

双击根目录下的 **`start_menu.bat`**，在弹出的中文菜单中输入数字即可使用全部已配置工具：

1. **主动脉直径 / AAA 自动分析**（输入 CT `.nii/.nii.gz` 或 DICOM 文件夹，自动分割并生成报告、曲线、MIP、拉直 CPR 与 3D `.stl` 模型）
2. **临床计算器工作台**（自动打开浏览器 `http://127.0.0.1:8765`，覆盖 56 个专科、643 个可运行工具）
3. **MedGemma 本地医学大模型对话**（基于 Ollama，在本地 GPU 离线问答）
4. **打开 VoxPlane 便携版 DICOM 阅片器**（无需安装，秒开大序列 CT/MPR/3D）
5. **运行 svZeroD 血流动力学搏动流演示**
6. **DICOM 影像匿名化脱敏工具**
7. **打开本说明文档 README.md**

> **从 GitHub 复现本工作台**：本仓库将 `repos/` 下的 47 个第三方医学项目登记为 Git Submodules，克隆时请附带 `--recursive`：
> ```bash
> git clone --recursive https://github.com/huanhuan0-0/VascularLab.git
> ```
> 本机 Python 虚拟环境（`envs/vasc`）、TotalSegmentator 模型权重（`models/`）与桌面应用（`apps/`）因体积庞大未上传至 Git，可按文中对应工具指引在本地重新安装（`uv venv envs\vasc --python 3.11`，安装 PyTorch CUDA 版及 `TotalSegmentator`、`svzerod`、`dicom-anonymizer` 等依赖）。

---

## 已装好并验证可用的工具

| 工具 | 干什么用 | 对血管外科的价值 | 怎么启动 | 验证状态 |
|---|---|---|---|---|
| **主动脉直径 / AAA 分析器**（自研） | 自动调用 TotalSegmentator（GPU）分割主动脉、髂动脉、肾脏与椎体，提取 3D 中心线，按 1 mm 弧长计算正交等效直径与长短轴，输出 CSV、曲线图、MIP、拉直 CPR、3D `.stl` 与中文报告 | 快速量化腹主动脉瘤/胸腹主动脉瘤最大径、椎体平面定位与肾下段近似范围，辅助术前评估与 3D 打印建模 | 菜单 `[1]`，或命令行 `envs\vasc\Scripts\python.exe tools\aorta_analyzer\aorta_analyzer.py` | 已通过 3/3 体模测试（直管 20 mm / 膨大 50 mm / 弯管 24 mm）+ 样例 CT 全流程验证（[report.md](demos/outputs/aorta_example/report.md)） |
| **TotalSegmentator 2.18.0**（GPU） | 全自动分割 CT 中 117 个解剖结构（含 `aorta`、`iliac_artery_*`、`common_carotid_artery_*`、`subclavian_artery_*`、`brachiocephalic_trunk`、`inferior_vena_cava`、双肾、C1–S1 椎体） | 血管与周围解剖快速自动勾画，可直接导出给 3D Slicer 或自定义分析管线 | 被主动脉分析器自动调用，或直接运行 `envs\vasc\Scripts\TotalSegmentator.exe` | 已在 RTX 5060 实测跑通（样例 CT 用时 89 秒，权重缓存于 `models\totalsegmentator\`） |
| **VoxPlane 2.15.0（便携版）** | 轻量桌面 DICOM 阅片软件，支持大序列 CT 秒开、MPR 多平面重建、MIP/MinIP、3D 体绘制 | 门诊或科研电脑无需安装 PACS 即可快速浏览、测量 CTA 与导入分割掩膜 | 菜单 `[4]`，或双击 `apps\VoxPlane\VoxPlane-2.15.0-windows-x64-portable.exe` | 已下载就绪（124.5 MB） |
| **Weasis 4.8.2 安装包** | 开源专业 DICOM 阅片软件（MSI 安装包，留待您按需安装） | 兼容 PACS/DICOMweb，适合更复杂的二维/三维影像对比 | 双击 `apps\Weasis\Weasis-4.8.2-x86-64.msi` 自行安装 | 安装包已下载（55.9 MB，未静默安装） |
| **临床计算器工作台** | 中文/英文双语临床评分与公式工作台，内置 643 个可执行计算器（含 **Wells DVT / PE**、**Caprini VTE** 等） | 查房、围术期 VTE 风险分层与教学核对；数据仅留在本地浏览器与内存 | 菜单 `[2]`（打开 `http://127.0.0.1:8765`） | VTE 单测 19/19 通过，已试算 Wells DVT（`CALC-0050`），Web 服务实测 HTTP 200 |
| **svZeroD 3.2 血流动力学演示** | 零维集总参数（Windkessel/RCR）血流动力学求解器 | 理解动脉分叉、血管阻力/顺应性对搏动压力（mmHg）和流量波形的影响，可做教学演示 | 菜单 `[5]`（运行 `demos\svzerod_demo.py`） | 已跑通仓库自带教学用分叉 RCR 模型，生成 `demos\outputs\svzerod_demo.png` |
| **DICOM 匿名化工具** | 封装 `dicom-anonymizer 2.1.0`，按 DICOM 标准批量脱敏患者姓名、ID、医院等标签 | 向外分享病例影像、导入 AI 训练或投稿前去除患者身份信息 | 菜单 `[6]`，或 `tools\anonymize.ps1 -In <源> -Out <目标>` | 已用注入假 PHI 的测试 DICOM 验证（姓名/ID 清空，医院替换为 `ANONYMIZED`） |
| **Ollama + MedGemma** | 本地离线运行的医学专用大语言模型（`medgemma:4b`，4.3B Q4_K_M，支持中文问答与视觉） | 断网/隐私场景下辅助查阅概念、整理文字草稿或教学探索（4B 小模型仍有事实偏差，不可直接用于临床决策） | 菜单 `[3]`（模型存储于 `apps\ollama\models\`） | 已在 RTX 5060 实测跑通（生成 416 tokens 用时 9.36 s，44.4 tok/s，测试问答见 [medgemma_test.txt](demos/medgemma_test.txt)） |

> **样例 CT 说明**：`data\samples\example_ct.nii.gz` 是 TotalSegmentator 自带的低分辨率（3 mm）裁剪腹部-盆腔 CT（覆盖 L4→T11，不含主动脉弓及完整胸主动脉，右髋可见金属伪影）。在真实薄层（≤1 mm）CTA 上，分析器的中心线平滑度、直径精度与节段识别会更好。
>
> **svZeroD 演示说明**：`demos\svzerod_demo.py` 使用的是 `SimVascular/svZeroDSolver` 仓库自带的教学用分叉 RCR 理想模型（`pulsatileFlow_bifurcationR_RCR_cycle_error.json`），**并非真实患者数据**。
>
> **临床计算器说明**：该开源库的条目目前标注 `"clinically_released": false`，部分条目尚缺原始文献版本号，**仅用于教学、科研与复核**，请以最新正式指南为准。

---

## 已下载的 47 个开源项目（按分类）

完整星数、许可证、更新时间与英文简介见自动生成的 **[CATALOG.md](CATALOG.md)**。以下按分类用一句话说明每个项目对血管外科医生的意义：

### 01. 主动脉与血管影像分割/分析（`repos/01_aorta_vascular_imaging/`）
- **TotalSegmentator**：CT/MR 超过 100 类结构的全自动分割神器，本工作台主动脉分析器的核心引擎。
- **vmtk**：血管建模工具包（VMTK），中心线提取、管壁曲率、分支几何与 CFD 网格处理的行业经典。
- **SlicerExtension-VMTK**：VMTK 的 3D Slicer 图形界面插件，不用写代码就能做血管中心线、拉直与支架测量。
- **vesselFM**：CVPR 2025 通用 3D 血管分割基础模型，适合跨模态（CT/MR/显微）小血管零样本分割探索。
- **cbDice**：MICCAI 2024 血管分割专用损失函数（Centerline Boundary Dice），训练小血管/分支模型时能显著提升连通性。
- **ADetect**：德国 DKFZ 开发的急诊 CT 主动脉夹层自动检测研究代码，思路极具临床急诊筛查参考价值。
- **Dataset_Type-B-Aortic-Dissection**：B 型主动脉夹层（TBAD）影像分割相关数据与基准说明。
- **Comprehensive-Segmentation-of-Type-A-Aortic-Dissection-with-Clinically-oriented-Evaluation**：面向临床指标评估的 A 型主动脉夹层真/假腔精细分割方案。
- **CarotidAnalyzer**：集成颈动脉裁剪、模型提取、中心线计算与交互可视化的桌面工具。
- **carotid-segmentation**：MICCAI 颈动脉血管壁分割挑战赛冠军方案代码，适合颈动脉斑块与管壁科研。
- **CSV-2026-Baseline**：ISBI 2026 颈动脉超声斑块分割与易损性评估挑战赛基线代码。
- **morphMan**：对患者个性化血管几何（如动脉瘤、弯曲度、狭窄）进行参数化“形变编辑”的科研工具。
- **Vessel-Centerline-Extraction**：交互式血管中心线提取小软件，适合教学演示中心线算法。
- **Automated_Aortic_Stent_Endpoint_Localisation_in_CT_Scans**：结合 TotalSegmentator 与中心线自动定位术后主动脉覆膜支架近/远端锚定点的管线，贴合 EVAR/TEVAR 随访场景。

### 02. 血流动力学与生物力学仿真（`repos/02_hemodynamics_biomech/`）
- **SimVascular**：从医学影像分割一路做到患者个性化 3D 血流仿真的全流程开源平台（斯坦福 Marsden 组）。
- **svZeroDSolver**：轻量级 C++ 零维血流动力学求解器（本工作台已内置 Python 演示）。
- **svOneDSolver**：一维可变形血管网络血流/压力波求解器，适合研究动脉树脉搏波传导。
- **SlicerSimVascular**：SimVascular 的 3D Slicer 模块集合，便于在 Slicer 中直接准备血流仿真模型。
- **AneuPy**：开源生成理想化或患者特异性腹主动脉瘤（AAA，含附壁血栓层）几何并划分网格的工具。
- **AAA-WSS-neural-surrogate**：用神经代理模型快速估算 AAA 瘤壁切应力（WSS），比传统 CFD 快几个数量级。
- **wss_mri_calculator**：基于 4D Flow MRI 计算血管壁切应力（WSS）的科研工具。
- **TBAD-CFD-Visualization**：用 SimVascular 和 ParaView 可视化 B 型夹层真假腔 CFD 结果的脚本参考。

### 03. 血管介入机器人、路径规划与超声（`repos/03_endovascular_robotics_ultrasound/`）
- **stEVE**：模块化血管腔内介入仿真环境，可用强化学习训练导丝/导管自主导航。
- **Embodied-Intelligence-in-Endovascular-Robot-Navigation**：血管介入手术机器人具身导航资料汇总，快速了解该方向最新进展。
- **path_planning_for_FEVAR**：针对开窗型腹主动脉腔内修复（FEVAR），从单张 2D 透视影像进行 3D 路径规划的 ICRA 论文代码。
- **cathaction**：血管介入动作与操作理解基准（Benchmark）。
- **UltraBot**：清华大学 *Nature Communications 2025* 自主颈动脉超声机器人系统代码，超声+AI 跨界代表作。

### 04. 通用医学影像 AI 基础框架（`repos/04_general_imaging_ai/`）
- **nnUNet**：医学影像分割领域“金标准”自配置框架，几乎所有血管分割竞赛冠军的底座。
- **MedSAM2**：面向 3D 医学影像与视频的“分割一切”提示式大模型，点几下即可交互勾画病灶或管腔。
- **tutorials**：MONAI 官方医学影像深度学习教程合集，适合入门自建分割/分类模型。
- **SlicerNNInteractive**：3D Slicer 的交互式 nnInteractive 分割插件，画几笔就能快速分割复杂解剖。
- **pyradiomics**：提取 CT/MR 影像组学（Radiomics）特征的经典 Python 包，适合斑块/血栓/瘤壁预后建模。

### 05. DICOM 阅片器与去标识化工具（`repos/05_viewers_dicom/`）
- **Viewers（OHIF）**：全球最流行的零足迹网页版 DICOM 阅片器源码，医院科研平台搭建首选参考。
- **dicom-anonymizer**：Kitware 维护的标准 DICOM 匿名化工具源码（本工作台菜单 `[6]` 已封装可用）。
- **voxplane**：高速轻量桌面 DICOM 阅片器源码（便携版已下载至 `apps\VoxPlane\`）。

### 06. 临床大模型、计算器与知识图谱（`repos/06_clinical_ai_llm/`）
- **clinical-calculator**：支持中文检索的临床计算器工作台（本工作台菜单 `[2]` 可直接启动）。
- **medgemma**：Google 开源医疗多模态大模型 MedGemma 的官方仓库与示例说明。
- **medvault**：集成本地 DICOM 阅片、TotalSegmentator 与 Ollama 的个人隐私影像工作站项目。
- **QASystemOnMedicalKG**：经典中文疾病中心医疗知识图谱与自动问答教学项目（星标 7,400+）。
- **MedAgentBench**：斯坦福构建的虚拟电子病历（EHR）环境，用来评测医疗大模型智能体。

### 07. 医学 AI 综述与资源清单（`repos/07_awesome_lists/`）
- **Awesome-AI4Med**：医疗大模型、多模态系统、公开数据集与评测基准大全。
- **MedLLMsPracticalGuide**：*Nature Reviews Bioengineering* 医疗大模型实践指南配套资源清单。
- **Project-Imaging-X**：汇总 1,000+ 公开医学影像数据集的索引仓库，写标书/找外部验证数据极有用。
- **SAM4MIS**：Segment Anything 在医学影像分割方向的开源项目汇总。
- **Awesome-Surgical-Video-Understanding**：手术视频理解任务、数据集与论文合集（腔内/开放手术录像分析灵感来源）。
- **SOTA-MedSeg**：历年医学影像分割竞赛 SOTA 方法整理。

### 08. 其他有趣的专业医学工具（`repos/08_other_fun/`）
- **NeuroKit**：NeuroKit2 生理信号（ECG、PPG、血压脉搏波、HRV 等）分析工具箱，血管与心血管生理研究神器。

*(注：清单中原计划的 `rmaphoh/AutoMorph` 眼底血管自动分析仓库因体积较大且 Git 连接反复中断已跳过，如您需要可日后单独克隆。)*

---

## 推荐的下一步

1. **安装 3D Slicer（强烈推荐）**：从 [slicer.org](https://www.slicer.org/) 下载安装后，在 Extension Manager 中搜索安装 **SlicerVMTK**、**TotalSegmentator**、**SlicerHeart** 扩展。它能直接打开本工作台生成的 `aorta_iliac.stl` 与分割 NIfTI，提供最直观的交互式 CTA 测量与支架术前规划体验。
2. **免费申请 TotalSegmentator 学术许可证**：访问 [backend.totalsegmentator.com/license-academic/](https://backend.totalsegmentator.com/license-academic/) 申请免费非商业许可后，即可解锁：
   - `totalseg_aorta_report`：官方主动脉关键解剖标志直径、节段长度/容积与 CPR 报告；
   - `heartchambers_highres`：亚毫米级高分辨心脏与升主动脉分割。
3. **尝试用您自己的薄层 CTA 验证**：先用菜单 `[6]` 脱敏，再用菜单 `[1]` 跑一遍主动脉分析器，对照工作站人工测量值感受误差与局限（尤其关注附壁血栓区域）。

---

## 隐私与安全提醒

- 本工作台所有影像分割、中心线测量、临床计算器、VoxPlane 阅片和大模型对话**均在您本机离线运行**，不会上传患者数据到云端（仅首次安装/拉取模型权重时联网）。
- **`dicom-anonymizer` 重要局限**：按 DICOM 标准（E.3.6）默认会**保留检查日期**（做匿名化替换而非彻底删除），且**无法去除图像像素内部烧录（burned-in）的文字信息**（如超声截图或部分老旧设备导出的患者姓名）。**对外分享或上传前务必人工逐张复核！**

## 免责声明

> 本工作台及其收录的所有开源项目**仅供科研、教学与技术探索用途，并非经过批准的医疗器械**，不可直接用于临床诊断、手术决策或处方依据。
> TotalSegmentator 的 `aorta` 标签在存在**附壁血栓（ILT）或主动脉夹层**时，可能仅覆盖增强管腔而忽略血栓或假腔，从而**低估真实血管外径**。所有测量结果必须由具有资质的医生在原始 CTA 多平面重建图像上人工复核。
