$ErrorActionPreference = "Continue"
$env:PYTHONUTF8 = "1"
$base = Split-Path -Parent $PSScriptRoot
$reposRoot = Join-Path $base "repos"
$outFile = Join-Path $base "CATALOG.md"

$catTitles = @{
    "01_aorta_vascular_imaging"           = "01. 主动脉与血管影像分割/分析"
    "02_hemodynamics_biomech"             = "02. 血流动力学与生物力学仿真"
    "03_endovascular_robotics_ultrasound" = "03. 血管介入机器人、路径规划与超声"
    "04_general_imaging_ai"               = "04. 通用医学影像 AI 基础框架"
    "05_viewers_dicom"                    = "05. DICOM 阅片器与去标识化工具"
    "06_clinical_ai_llm"                  = "06. 临床大模型、计算器与知识图谱"
    "07_awesome_lists"                    = "07. 医学 AI 综述与资源清单"
    "08_other_fun"                        = "08. 其他有趣的专业医学工具"
}

$lines = New-Object System.Collections.Generic.List[string]
$lines.Add("# VascularLab 本地仓库目录 (CATALOG)")
$lines.Add("")
$lines.Add("由 ``tools/build_catalog.ps1`` 通过 GitHub CLI 自动生成。生成时间：$(Get-Date -Format 'yyyy-MM-dd HH:mm')")
$lines.Add("")

$total = 0
$catDirs = Get-ChildItem -Path $reposRoot -Directory | Sort-Object Name
foreach ($catDir in $catDirs) {
    $catKey = $catDir.Name
    $title = if ($catTitles.ContainsKey($catKey)) { $catTitles[$catKey] } else { $catKey }
    $lines.Add("## $title")
    $lines.Add("")
    $lines.Add("| 项目 | Stars | 许可证 | 最近更新 | 简介 |")
    $lines.Add("|---|---:|---|---|---|")

    $subDirs = Get-ChildItem -Path $catDir.FullName -Directory | Sort-Object Name
    foreach ($sub in $subDirs) {
        if (-not (Test-Path (Join-Path $sub.FullName ".git"))) { continue }
        $total++
        $remoteUrl = (& git -C $sub.FullName remote get-url origin 2>$null)
        $slug = ""
        if ($remoteUrl -match "github\.com[:/]([^/]+/[^/.]+?)(?:\.git)?$") {
            $slug = $Matches[1]
        }
        $stars = "-"
        $lic = "-"
        $pushed = "-"
        $desc = ""
        if ($slug) {
            try {
                $raw = & gh repo view $slug --json stargazerCount,description,licenseInfo,pushedAt 2>$null
                if ($LASTEXITCODE -eq 0 -and $raw) {
                    $obj = $raw | ConvertFrom-Json
                    $stars = "$($obj.stargazerCount)"
                    if ($obj.licenseInfo -and $obj.licenseInfo.spdxId) {
                        $lic = $obj.licenseInfo.spdxId
                    } elseif ($obj.licenseInfo -and $obj.licenseInfo.name) {
                        $lic = $obj.licenseInfo.name
                    }
                    if ($obj.pushedAt) {
                        $pushed = "$($obj.pushedAt)".Substring(0, 10)
                    }
                    if ($obj.description) {
                        $desc = ("$($obj.description)" -replace '\|', '&#124;' -replace "`r?`n", " ").Trim()
                    }
                }
            } catch {
                # leave defaults
            }
            $link = "[$slug](https://github.com/$slug)"
        } else {
            $link = $sub.Name
        }
        $lines.Add("| $link | $stars | $lic | $pushed | $desc |")
    }
    $lines.Add("")
}

$lines.Insert(3, "共收录本地已克隆仓库：**$total** 个。")
$lines.Insert(4, "")

[System.IO.File]::WriteAllText($outFile, ($lines -join "`n"), (New-Object System.Text.UTF8Encoding $false))
Write-Output "Generated $outFile with $total repositories."
