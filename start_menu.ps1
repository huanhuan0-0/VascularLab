$ErrorActionPreference = "Continue"
$env:PYTHONUTF8 = "1"
$labRoot = $PSScriptRoot
$py = Join-Path $labRoot "envs\vasc\Scripts\python.exe"
$env:TOTALSEG_HOME_DIR = Join-Path $labRoot "models\totalsegmentator"
$env:OLLAMA_MODELS = Join-Path $labRoot "apps\ollama\models"
$ollamaExe = Join-Path $labRoot "apps\ollama\bin\ollama.exe"
$calcScript = Join-Path $labRoot "repos\06_clinical_ai_llm\clinical-calculator\scripts\clinical_workbench.py"
$aortaScript = Join-Path $labRoot "tools\aorta_analyzer\aorta_analyzer.py"
$anonScript = Join-Path $labRoot "tools\anonymize.ps1"
$svDemoScript = Join-Path $labRoot "demos\svzerod_demo.py"
$readmePath = Join-Path $labRoot "README.md"

function Get-MedGemmaModel {
    if (-not (Test-Path $ollamaExe)) { return "medgemma:4b" }
    $list = & $ollamaExe list 2>$null
    foreach ($line in $list) {
        if ($line -match "^(medgemma[^\s]*|hf\.co/[^\s]*medgemma[^\s]*)") {
            return $Matches[1]
        }
    }
    return "medgemma:4b"
}

function Ensure-OllamaServe {
    $running = Get-Process -Name "ollama" -ErrorAction SilentlyContinue
    if (-not $running) {
        Write-Host "正在后台启动 Ollama 服务（模型目录：$env:OLLAMA_MODELS）..." -ForegroundColor Cyan
        Start-Process -FilePath $ollamaExe -ArgumentList "serve" -WindowStyle Hidden
        Start-Sleep -Seconds 3
    }
}

while ($true) {
    Clear-Host
    Write-Host "=====================================================" -ForegroundColor Cyan
    Write-Host "   VascularLab - 血管外科本地 AI 工作台" -ForegroundColor Yellow
    Write-Host "   （仅供科研与教学用途，非医疗器械）" -ForegroundColor DarkGray
    Write-Host "=====================================================" -ForegroundColor Cyan
    Write-Host ""
    Write-Host "  [1] 主动脉直径 / AAA 自动分析（TotalSegmentator + 中心线/CPR/STL）"
    Write-Host "  [2] 临床计算器工作台（浏览器打开 127.0.0.1:8765）"
    Write-Host "  [3] MedGemma 本地医学大模型对话（Ollama）"
    Write-Host "  [4] 打开 VoxPlane 便携版 DICOM 阅片器"
    Write-Host "  [5] 运行 svZeroD 血流动力学搏动流演示"
    Write-Host "  [6] DICOM 影像匿名化脱敏工具"
    Write-Host "  [7] 打开使用说明 README.md"
    Write-Host "  [0] 退出"
    Write-Host ""
    $choice = Read-Host "请输入编号并回车"

    switch ($choice) {
        "1" {
            $inPath = Read-Host "请输入 CT 文件（.nii/.nii.gz）或 DICOM 文件夹路径"
            if (-not $inPath) { Write-Host "路径为空。" -ForegroundColor Red; Pause; break }
            $inPath = $inPath.Trim('"')
            $sex = Read-Host "参考性别 [male/female，默认 male]"
            if ($sex -ne "female") { $sex = "male" }
            $fastAns = Read-Host "是否使用快速低分辨率模式 --fast? [y/N]"
            $ts = Get-Date -Format "yyyyMMdd_HHmmss"
            $outDir = Join-Path $labRoot "demos\outputs\aorta_run_$ts"
            $argsList = @($aortaScript, "-i", $inPath, "-o", $outDir, "--sex", $sex)
            if ($fastAns -eq "y" -or $fastAns -eq "Y") { $argsList += "--fast" }
            Write-Host "正在分析，结果将输出到：$outDir" -ForegroundColor Cyan
            & $py @argsList
            if (Test-Path (Join-Path $outDir "report.md")) {
                Start-Process explorer.exe $outDir
            }
            Pause
        }
        "2" {
            if (-not (Test-Path $calcScript)) {
                Write-Host "未找到临床计算器脚本：$calcScript" -ForegroundColor Red
            } else {
                Write-Host "正在启动临床计算器工作台（关闭窗口或按 Ctrl+C 停止）..." -ForegroundColor Cyan
                & $py $calcScript --open
            }
            Pause
        }
        "3" {
            if (-not (Test-Path $ollamaExe)) {
                Write-Host "未找到 Ollama：$ollamaExe" -ForegroundColor Red
                Pause; break
            }
            Ensure-OllamaServe
            $model = Get-MedGemmaModel
            Write-Host "正在进入 MedGemma 对话（模型：$model，输入 /bye 退出）..." -ForegroundColor Cyan
            & $ollamaExe run $model
            Pause
        }
        "4" {
            $vpDir = Join-Path $labRoot "apps\VoxPlane"
            $vpExe = Get-ChildItem -Path $vpDir -Filter "*.exe" -ErrorAction SilentlyContinue | Select-Object -First 1
            if ($vpExe) {
                Start-Process -FilePath $vpExe.FullName
                Write-Host "已启动：$($vpExe.Name)" -ForegroundColor Green
            } else {
                Write-Host "未找到 VoxPlane 可执行文件：$vpDir" -ForegroundColor Red
            }
            Pause
        }
        "5" {
            if (-not (Test-Path $svDemoScript)) {
                Write-Host "未找到演示脚本：$svDemoScript" -ForegroundColor Red
            } else {
                & $py $svDemoScript
                $png = Join-Path $labRoot "demos\outputs\svzerod_demo.png"
                if (Test-Path $png) { Start-Process $png }
            }
            Pause
        }
        "6" {
            $dIn = Read-Host "请输入原始 DICOM 文件夹路径"
            $dOut = Read-Host "请输入输出匿名化文件夹路径"
            if ($dIn -and $dOut) {
                & powershell -ExecutionPolicy Bypass -File $anonScript -In $dIn.Trim('"') -Out $dOut.Trim('"')
            } else {
                Write-Host "输入或输出路径为空。" -ForegroundColor Red
            }
            Pause
        }
        "7" {
            if (Test-Path $readmePath) { Start-Process $readmePath }
            else { Write-Host "未找到 README.md" -ForegroundColor Red; Pause }
        }
        "0" { exit 0 }
        default { Write-Host "无效选项。" -ForegroundColor Yellow; Start-Sleep -Seconds 1 }
    }
}
