# scripts/build_fastdds_3.6.1.ps1 —— Windows/MSVC 下从源码压缩包重建 thirdparty 三件套
#
# 功能（与 scripts/build_fastdds_3.6.1.sh 同思路，Linux 侧见该脚本与 docs/manual/thirdparty-rebuild.md）：
#   以 -srcdir 中的 eProsima 官方发布压缩包（*.tar.gz，与压缩包同名的目录已解压则跳过）
#   为源，按 -outroot 指定的 thirdparty 风格根目录重建，产物按编译器分代存放
#   （本脚本分代 = MSVC 工具集版本，如 msvc-14.44，即 VS2022 v143 的 14.44）：
#
#       <o>/msvc-<N.NN>/Fast-DDS-<ver>/install/          foonathan_memory_vendor + fastcdr + fastdds
#       <o>/msvc-<N.NN>/Fast-DDS-python-<ver>/install/   SWIG Python 绑定（需 swig 4.0.x）
#       <o>/msvc-<N.NN>/Fast-DDS-Gen-<ver>/              fastddsgen.jar + scripts（Java 产物与编译器无关）
#
#   编译产物布局与仓库 thirdparty/ 一致（多一层 msvc-<N.NN>/ 代目录），把对应代
#   目录整体覆盖 thirdparty 即可切换基线。
#
# 与 Linux 版的机制映射：
#   --gcc N（产物 gcc-<N>）          → --msvc N.NN（产物 msvc-<N.NN>，-T v142,version=N.NN 带族名钉住工具集）
#   CC/CXX 环境变量透传 vendor 内层  → CMAKE_GENERATOR/_PLATFORM/_TOOLSET 环境变量
#                                       （CMake 原生认这三个，vendor 的 ExternalProject 内层构建据此继承）
#   -DCMAKE_BUILD_TYPE + -j          → 多配置生成器：--config Release + --parallel（MSBuild /m）
#   apt 询问 y/n 自动安装            → winget 装 cmake/git/python/java，choco 装 swig(4.0.2)；
#                                       同样 y/n 询问、装完复核、装不了的（VS 工具集/swig 版本过高）硬报错
#   libfastdds.so 校验               → lib/fastdds*.lib（导入库）+ bin/fastdds*.dll
#
# VS 实例选择：工具集版本与 VS 版本解耦——优先用映射年份的 VS 实例（14.29→VS2019、
#   14.3x/14.4x→VS2022），该实例没装对应工具集时回退到任意含该工具集的实例
#   （如 VS2026 用 "Visual Studio 18 2026" 生成器 + -T v142,version=14.29，要求 cmake >= 4.2）。
#
# 用法（cmd 或 PowerShell 下）：
#   scripts\build_fastdds_3.6.1.bat [--msvc 14.44] [-d DIR] [-o DIR] [-j N]
#                                   [--opensslroot DIR] [--skippython]
#
# 参数（统一小写：-单字符 / --多字符）：
#   --msvc N.NN      MSVC 工具集版本，默认 14.44（VS2022 v143，thirdparty 默认基线）；仅支持
#                    14.29（v142，VS2019）、14.44（v143）、14.51（v145，VS2026）；14.16 (v141)
#                    不支持，Fast-DDS 3.6.1 源码按 v142+ STL 书写，v141 下多处编译失败
#   -d DIR           源码目录（内含官方发布压缩包；默认 <仓库根>\tmp\source_code）
#   -o DIR           thirdparty 风格输出根目录（默认 <仓库根>\tmp\thirdparty）
#   -j N             并行编译线程数（默认 NUMBER_OF_PROCESSORS）
#   --opensslroot DIR  OpenSSL 根目录（Win64 OpenSSL 安装目录，如 C:\Program Files\OpenSSL-Win64）
#
# asio / tinyxml2 / swigwin 源码自动发现（无需传参）：脚本在 -d 源码目录的 thirdparty\ 与顶层查找
#   asio-*（取其 include\asio.hpp）、tinyxml2-*（取其 tinyxml2.h + tinyxml2.cpp，以
#   TINYXML2_FROM_SOURCE=ON 源码直编进 fastdds）与 swigwin-*（取其根目录 swig.exe，
#   版本须 < 4.2，会以 -DSWIG_EXECUTABLE 透传给 Python 绑定构建），
#   多版本并存取名字排序最高者。asio/tinyxml2 未发现时预检报错并给放置指引
#   （源码包禁止联网下载）；swigwin 未发现则从 PATH 探测或进询问安装清单（choco）。
#   --skippython     跳过 SWIG Python 绑定（机器无 swig < 4.2 时可先编出 C++ 三件）
#   -h / --help      显示本帮助
#
# 联网点说明（源码包禁止脚本联网下载，避免版本错乱与用户网络受限，由 Yomk 随包提供）：
#   - 源码包共 7 个：6 个 eProsima 官方发布包 + memory-vendor-<v>.tar.gz
#     （foonathan_memory_vendor 压缩包只是包装壳，实际 memory 源码由其 ExternalProject
#     从 GitHub 克隆，脚本会打补丁改为引用本地压缩包，保证离线且版本一致；缺包则预检直接报错）
#   - 允许联网的仅限编译工具链（预检询问 y/n 自动安装：winget/choco）
#     与 Fast-DDS-Gen 首次 gradle 构建下载的 gradle 发行版及依赖（Java 侧工具，非源码包）。

param(
    [string]$msvc = "14.44",
    [Alias('d')][string]$srcdir = "",
    [Alias('o')][string]$outroot = "",
    [Alias('j')][int]$jobs = $env:NUMBER_OF_PROCESSORS,
    [string]$opensslroot = "",
    [switch]$skippython,
    [switch]$help
)

$ErrorActionPreference = "Stop"

# ========== 仓库定位 ==========
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path

# 解压统一用 Windows 自带 bsdtar（System32）：GNU tar（如 Git 自带）会把 C:\ 路径里的
# "C:" 当远程主机名（"Cannot connect to C:"），且不认 zip
$script:tarExe = Join-Path $env:SystemRoot "System32\tar.exe"
if (-not (Test-Path $script:tarExe)) { $script:tarExe = "tar" }

function Usage {
    foreach ($line in Get-Content $PSCommandPath) {
        if ($line -match '^param\(') { break }
        if ($line -notmatch '^#') { continue }
        $line -replace '^#\s?', ''
    }
    exit 0
}
if ($help) { Usage }

function Info { param([string]$m) Write-Host "[INFO] $m" }
function Warn { param([string]$m) Write-Host "[WARN] $m" -ForegroundColor Yellow }
function Die  { param([string]$m) Write-Host "[ERROR] $m" -ForegroundColor Red; exit 1 }

# ========== 默认参数 ==========
if (-not $srcdir)  { $srcdir  = Join-Path $repoRoot "tmp\source_code" }
if (-not $outroot) { $outroot = Join-Path $repoRoot "tmp\thirdparty" }
if ($jobs -lt 1)   { $jobs = 4 }
if (-not (Test-Path $srcdir)) { Die "源码目录不存在: $srcdir" }
$srcdir = (Get-Item $srcdir).FullName
New-Item -ItemType Directory -Force -Path $outroot | Out-Null
$outroot = (Get-Item $outroot).FullName

# MSVC 工具集规格：必须带族名（v142/v143/...），否则 CMake 会拼上生成器默认工具集名
# （如 VS2026 的 v145），"v145,version=14.29" 这种跨族组合会被 MSBuild 拒绝。
# 族名按 VS 发行代确定（注意 14.44 属 v143 家族而非 v144，v144 不存在）。
# 仅支持三个精确版本（对应仓库基线，与 preferred VS 大版本一并在此钉死）。
# 不含 14.16 (v141)：Fast-DDS 3.6.1 源码按 MSVC v142+ 的 STL 书写，v141 下
#   std::tolower 重载/make_shared/收缩转换等多处编译失败（官方平台矩阵也只有 v142+）
$msvcFamilies = @{
    "14.29" = @{ Family = "v142"; PrefVsMajor = "16" }
    "14.44" = @{ Family = "v143"; PrefVsMajor = "17" }
    "14.51" = @{ Family = "v145"; PrefVsMajor = "18" }
}
if (-not $msvcFamilies.ContainsKey($msvc)) {
    Die "不支持的 MSVC 版本: $msvc（仅支持: 14.29 / 14.44 / 14.51）"
}
$toolsetFamily = $msvcFamilies[$msvc].Family
$prefVsMajor = $msvcFamilies[$msvc].PrefVsMajor
$toolsetSpec = "$toolsetFamily,version=$msvc"
$GenName = "msvc-$msvc"

# 源码树内自动发现第三方依赖源码目录（无需传参）：
#   约定 <srcdir>\thirdparty\<name>-<ver>\ 或 <srcdir>\<name>-<ver>\，
#   多版本并存取名字排序最高者；$Files 须全部存在于 $SubDir（或目录根）才算命中
function Find-SourceDepDir {
    param([string]$Name, [string[]]$Files, [string]$SubDir = "")
    foreach ($root in @((Join-Path $srcdir "thirdparty"), $srcdir)) {
        $dirs = @(Get-ChildItem $root -Directory -Filter "$Name-*" -ErrorAction SilentlyContinue |
            Sort-Object Name -Descending)
        foreach ($d in $dirs) {
            $base = if ($SubDir) { Join-Path $d.FullName $SubDir } else { $d.FullName }
            $ok = $true
            foreach ($f in $Files) {
                if (-not (Test-Path (Join-Path $base $f))) { $ok = $false; break }
            }
            if ($ok) { return $base }
        }
    }
    return ""
}

# CMake 注入路径统一正斜杠（规避反斜杠转义歧义）
function CMakePath { param([string]$p) return $p.Replace('\', '/') }

# ========== 版本钉死（脚本基线绑定 3.6.1，依赖集配套不可混用） ==========
$fastDdsVer   = "3.6.1"
$fastCdrVer   = "2.3.5"
$foonathanVer = "1.4.1"
$pythonVer    = "2.6.1"
$genVer       = "4.3.0"
$idlParserVer = "4.3.0"

# 关键路径：构建目录与产物均按 MSVC 版本分代（build-msvc-<N.NN> / msvc-<N.NN>），互不覆盖
$buildRoot  = Join-Path $srcdir "build-$GenName"
$ddsInstall = Join-Path $outroot "$GenName\Fast-DDS-$fastDdsVer\install"
$pyInstall  = Join-Path $outroot "$GenName\Fast-DDS-python-$pythonVer\install"

# ========== 压缩包解压 ==========
function Extract-Pkg {
    param([string]$Name)
    $archive = Join-Path $srcdir "$Name.tar.gz"
    if (-not (Test-Path $archive)) { Die "缺少压缩包: $archive" }
    if (Test-Path (Join-Path $srcdir $Name)) {
        Info "源码已存在，跳过解压: $Name"
    } else {
        Info "解压 $Name.tar.gz ..."
        Invoke-Native { & $script:tarExe -xzf $archive -C $srcdir }
        if ($LASTEXITCODE -ne 0) { Die "解压失败: $archive" }
        if (-not (Test-Path (Join-Path $srcdir $Name))) {
            Die "解压后未得到目录 $Name（压缩包顶层名与包名不一致）"
        }
    }
}

# ========== 预检 1：源码压缩包齐全性 + 版本一致性 ==========
# 源码包共 7 个（脚本基线 3.6.1 配套依赖集），禁止脚本联网下载，缺包直接报错：
#   memory-vendor 为 foonathan_memory 真身（vendor 壳的外部源码，GitHub tag 归档）
function Test-Sources {
    $problems = @()
    foreach ($pkg in @(
        "foonathan_memory_vendor-$foonathanVer",
        "memory-vendor-$foonathanVer",
        "Fast-CDR-$fastCdrVer",
        "Fast-DDS-$fastDdsVer",
        "Fast-DDS-python-$pythonVer",
        "Fast-DDS-Gen-$genVer",
        "IDL-Parser-$idlParserVer")) {
        if (-not (Test-Path (Join-Path $srcdir "$pkg.tar.gz"))) { $problems += "缺少压缩包: $pkg.tar.gz" }
    }

    # 已解压目录的版本声明复核（未解压则跳过，届时由 Extract-Pkg 解压）
    $checks = @(
        @{ Dir = "Fast-DDS-$fastDdsVer";  File = "CMakeLists.txt"; Pat = "project\(fastdds VERSION `"$fastDdsVer" },
        @{ Dir = "Fast-CDR-$fastCdrVer";  File = "CMakeLists.txt"; Pat = "project\(fastcdr VERSION $fastCdrVer" },
        @{ Dir = "foonathan_memory_vendor-$foonathanVer"; File = "CMakeLists.txt"; Pat = "project\(foonathan_memory_vendor VERSION `"$foonathanVer`"" },
        @{ Dir = "Fast-DDS-python-$pythonVer"; File = "fastdds_python\CMakeLists.txt"; Pat = "project\(fastdds_python VERSION $pythonVer"; PythonOnly = $true }
    )
    foreach ($c in $checks) {
        if ($c.PythonOnly -and $skippython) { continue }
        $f = Join-Path $srcdir (Join-Path $c.Dir $c.File)
        if ((Test-Path $f) -and -not (Select-String -Path $f -Pattern $c.Pat -Quiet)) {
            $problems += "$($c.Dir) 源码目录存在但版本声明与基线不符"
        }
    }

    if ($problems.Count -gt 0) {
        Write-Host "[ERROR] 源码压缩包检查失败（脚本基线: Fast-DDS $fastDdsVer 配套依赖集）:" -ForegroundColor Red
        foreach ($p in $problems) { Write-Host "  - $p" -ForegroundColor Red }
        Die "请将 3.6.1 所需的 7 个源码压缩包放入 $srcdir 后重跑（脚本不联网下载源码，由 Yomk 统一提供）"
    }

    Info "源码检查通过: 7 个压缩包齐全（Fast-DDS $fastDdsVer 配套依赖集，离线模式）"
    $script:memArchive = Join-Path $srcdir "memory-vendor-$foonathanVer.tar.gz"
}

# ========== vendor 离线补丁：把内层 git 拉取替换为本地压缩包（源码包禁止联网，补丁必须生效） ==========
# foonathan_memory_vendor 的 ExternalProject 写死 GIT_REPOSITORY/GIT_TAG（联网克隆），
# 且不透传外部 CMAKE_ARGS，故仿照 gen 子模块填充的手法直接 patch 其 CMakeLists
function Patch-VendorOffline {
    $vendorCm = Join-Path $srcdir "foonathan_memory_vendor-$foonathanVer\CMakeLists.txt"
    # URL 路径必须用正斜杠（CMake 字符串里反斜杠是转义符，"C:\Users" 会报 Invalid character escape）
    $memUrl = $script:memArchive.Replace('\', '/')
    $lines = Get-Content $vendorCm
    if ($lines -match "GIT_REPOSITORY https://github.com/eProsima/memory.git") {
        Info "vendor 离线补丁: GIT_REPOSITORY -> URL $memUrl"
        $lines = $lines | Where-Object { $_ -notmatch "GIT_TAG vendor-" }
        $lines = $lines | ForEach-Object {
            $_.Replace("GIT_REPOSITORY https://github.com/eProsima/memory.git", 'URL "' + $memUrl + '"')
        }
        Set-Content -Path $vendorCm -Value $lines
    } else {
        # 幂等修复：此前已打过补丁但 URL 含反斜杠的残留
        $lines = $lines | ForEach-Object {
            if ($_ -match '^\s*URL ".*\\') { 'URL "' + $memUrl + '"' } else { $_ }
        }
        Set-Content -Path $vendorCm -Value $lines
    }
    if (-not (Select-String -Path $vendorCm -Pattern ('URL "' + [regex]::Escape($memUrl) + '"') -Quiet)) {
        Die "vendor 离线补丁未生效，请检查 $vendorCm"
    }
}

# ========== 预检 2：编译环境完整性，缺失时询问是否自动安装（Linux 版 check_env 同构） ==========
#   - problems（无法自动安装，进询问前硬报错）：VS/工具集缺失、swig 版本过高、
#     三方依赖缺失（asio/tinyxml2 源码未放入源码目录、OpenSSL 未安装）
#   - missing（可自动安装，询问 y 后装）：cmake/git/python/swig/java（winget/choco）
#   - 非交互（stdin 关闭/EOF）时默认不安装，交由用户手动处理
function Test-Env {
    $problems = @()
    $missing = @()

    # ---- cmake ----
    $cmake = Get-Command cmake -ErrorAction SilentlyContinue
    $cmakeVer = $null
    if ($cmake) {
        $cmakeVer = (& cmake --version | Select-Object -First 1) -replace "^cmake version\s+", ""
        $cmakeVer = ($cmakeVer -split "-")[0]
        if ([version]$cmakeVer -lt [version]"3.24") {
            $problems += "cmake 版本过低: $cmakeVer（需 >= 3.24），请手动升级"
        }
    } else {
        $missing += "cmake"
    }

    # ---- 编译器：VS 实例 + 精确 MSVC 工具集（无法无人值守安装，归入 problems） ----
    $vswhere = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
    if (-not (Test-Path $vswhere)) {
        $problems += "未找到 vswhere（Visual Studio Installer），请安装 Visual Studio 并勾选 '使用 C++ 的桌面开发'"
    } else {
        $vsGenByMajor = @{
            "15" = "Visual Studio 15 2017"
            "16" = "Visual Studio 16 2019"
            "17" = "Visual Studio 17 2022"
            "18" = "Visual Studio 18 2026"
        }
        $instances = @(& $vswhere -all -products * `
            -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 `
            -format json | ConvertFrom-Json)
        $instances = $instances | Sort-Object { [version]$_.installationVersion } -Descending
        if (-not $instances -or $instances.Count -eq 0) {
            $problems += "未检测到任何含 C++ 工具集的 VS 实例。VS Installer 中勾选 '使用 C++ 的桌面开发' 工作负载"
        } else {
            # 先取偏好年份实例（无则取最新实例），再核对其工具集目录
            $chosen = $instances | Where-Object { ([version]$_.installationVersion).Major -eq $prefVsMajor } |
                Select-Object -First 1
            if (-not $chosen) { $chosen = $instances | Select-Object -First 1 }
            $toolsetDir = Get-ChildItem (Join-Path $chosen.installationPath "VC\Tools\MSVC") `
                -Directory -Filter "$msvc*" -ErrorAction SilentlyContinue | Select-Object -First 1
            if (-not $toolsetDir) {
                # 偏好实例没有该工具集：扫描其余实例（新→旧），回退到任意含该工具集者
                foreach ($inst in $instances) {
                    $t = Get-ChildItem (Join-Path $inst.installationPath "VC\Tools\MSVC") `
                        -Directory -Filter "$msvc*" -ErrorAction SilentlyContinue | Select-Object -First 1
                    if ($t) { $chosen = $inst; $toolsetDir = $t; break }
                }
            }
            if (-not $toolsetDir) {
                $problems += ("所有 VS 实例均缺少 MSVC $msvc 工具集。VS Installer 单组件中勾选 " +
                    "'MSVC v142 - VS 2019 C++ x64/x86 生成工具(v14.29)'（或用 --msvc 指定已装版本）")
            } else {
                # 平台工具集的 MSBuild 定义与编译器目录是两个独立组件：
                # 编译器目录在（VC\Tools\MSVC\<版本>）而 MSBuild targets 缺失时，
                # 构建会以 MSB8020（无法找到平台工具集）失败，故在此一并预检
                $ptDir = Get-ChildItem (Join-Path $chosen.installationPath "MSBuild\Microsoft\VC") `
                    -Directory -ErrorAction SilentlyContinue |
                    ForEach-Object { Join-Path $_.FullName "Platforms\x64\PlatformToolsets\$toolsetFamily" } |
                    Where-Object { Test-Path $_ } |
                    Select-Object -First 1
                if (-not $ptDir) {
                    $problems += ("实例 $($chosen.installationPath) 缺少 $toolsetFamily 平台工具集的 MSBuild 定义" +
                        "（编译器 $msvc 在，MSBuild targets 缺失，构建会报 MSB8020）。请在 VS Installer 单组件中安装" +
                        "对应 'MSVC $toolsetFamily' 生成工具组件，或从装有该工具集的 VS 实例拷贝 " +
                        "MSBuild\Microsoft\VC\<vXXX>\Platforms 目录")
                } else {
                    $vsMajor = ([version]$chosen.installationVersion).Major
                    if (-not $vsGenByMajor.ContainsKey("$vsMajor")) {
                        $problems += "VS 实例版本 $vsMajor 尚无生成器映射（$msvc 工具集所在实例: $($chosen.installationPath)）"
                    } else {
                        $script:vsGen = $vsGenByMajor["$vsMajor"]
                        if ($vsMajor -ge 18 -and $cmakeVer -and [version]$cmakeVer -lt [version]"4.2") {
                            $problems += "cmake $cmakeVer 过低：VS2026(18) 的 'Visual Studio 18 2026' 生成器要求 cmake >= 4.2"
                        }
                        Info "VS 实例: $($chosen.installationPath)（工具集 $msvc 于 $toolsetDir，平台工具集定义于 $ptDir，生成器 '$script:vsGen'，x64）"
                    }
                }
            }
        }
    }

    # ---- git（gen 假仓初始化 / vendor 在线克隆兜底） ----
    if (-not (Get-Command git -ErrorAction SilentlyContinue)) { $missing += "git" }

    # 依赖源码包（asio-* / tinyxml2-* / swigwin-*）未解压时自动解压（放入即用，与 7 包一致）；
    # 同名 .tar.gz 与 .zip 并存时只解压一次（目录已存在即跳过，幂等）。
    # 必须在 asio/tinyxml2/swig 的发现逻辑之前执行
    foreach ($pat in @("asio-*", "tinyxml2-*", "swigwin-*")) {
        $depArchives = @(Get-ChildItem $srcdir -File -Filter "$pat.tar.gz" -ErrorAction SilentlyContinue) +
            @(Get-ChildItem $srcdir -File -Filter "$pat.zip" -ErrorAction SilentlyContinue)
        foreach ($a in $depArchives) {
            $pkgName = $a.Name -replace "\.(tar\.gz|zip)$", ""
            if (-not (Test-Path (Join-Path $srcdir $pkgName))) {
                Info "解压 $($a.Name) ..."
                Invoke-Native { & $script:tarExe -xf $a.FullName -C $srcdir }
                if ($LASTEXITCODE -ne 0) { Die "解压失败: $($a.FullName)" }
            }
        }
    }

    # ---- Python + 头文件 + swig（Python 绑定依赖；标准安装自带头文件） ----
    if (-not $skippython) {
        $py = Get-Command python -ErrorAction SilentlyContinue
        if (-not $py) { $py = Get-Command python3 -ErrorAction SilentlyContinue }
        if (-not $py) {
            $missing += "python"
        } else {
            $pyInc = & $py.Source -c "import sysconfig; print(sysconfig.get_paths()['include'])"
            if (-not $pyInc -or -not (Test-Path (Join-Path $pyInc "Python.h"))) {
                $problems += "未找到 Python.h（$pyInc），Python 绑定无法编译（重装 Python 或加 --skippython 先只编 C++ 三件）"
            }
        }
        # swig：源码树自动发现（swigwin-* / swig-*，根目录含 swig.exe）> PATH 探测；
        # 均无则进询问安装清单（choco）；发现但版本过高/无法执行则 problems（无法自动降级）
        $script:swigExe = ""
        $foundSwig = Find-SourceDepDir -Name "swigwin" -Files @("swig.exe")
        if (-not $foundSwig) { $foundSwig = Find-SourceDepDir -Name "swig" -Files @("swig.exe") }
        $swigPath = ""
        if ($foundSwig) {
            $swigPath = Join-Path $foundSwig "swig.exe"
        } else {
            $swig = Get-Command swig -ErrorAction SilentlyContinue
            if ($swig) { $swigPath = $swig.Source }
        }
        if ($swigPath) {
            $script:swigExe = $swigPath
            $sv = ""
            try { $sv = (& $script:swigExe -version 2>&1 | Select-String -Pattern "^SWIG Version\s+(\S+)").Matches[0].Groups[1].Value } catch { $sv = "" }
            if (-not $sv) {
                $problems += "swig.exe 无法执行（文件损坏或架构不匹配？请重新下载官方 swigwin）: $swigPath"
            } else {
                if ($foundSwig) { Info "发现 swig: $foundSwig（SWIG $sv）" }
                if ([version]($sv -split "-")[0] -ge [version]"4.2") {
                    $problems += "swig 版本过高（Fast DDS Python 绑定要求 < 4.2，当前: $sv），请换 swig 4.0.x / 4.1.x" +
                        $(if ($foundSwig) { " 放入源码目录" } else { "（choco 的 swig 包即 4.0.2，可 choco install swig 降级）" })
                }
            }
        } else {
            $missing += "swig"
        }
    }

    # ---- Java（gen 的 gradle 构建） ----
    if (-not (Get-Command java -ErrorAction SilentlyContinue) -and -not $env:JAVA_HOME) {
        $missing += "java"
    }

    # ---- 三方依赖：asio（header-only）/ tinyxml2 / OpenSSL ----
    # asio/tinyxml2 从源码树自动发现（thirdparty\ 或顶层下的 asio-* / tinyxml2-*），
    # 未发现即 problems（源码包禁止联网下载，由用户放置）；OpenSSL 走 --opensslroot / 环境变量
    $script:asioinclude = ""
    $script:tinyxml2src = ""
    $foundAsio = Find-SourceDepDir -Name "asio" -Files @("asio.hpp") -SubDir "include"
    if ($foundAsio) {
        $script:asioinclude = $foundAsio
        Info "发现 asio 源码: $foundAsio"
    } else {
        $problems += "源码目录未发现 asio 源码：请将 asio-*.zip 解压到 $srcdir\thirdparty\ 或 $srcdir 下" +
            "（需 <目录>\include\asio.hpp），或设环境变量 ASIO_INCLUDE_DIR"
    }
    $foundTinyxml2 = Find-SourceDepDir -Name "tinyxml2" -Files @("tinyxml2.h", "tinyxml2.cpp")
    if ($foundTinyxml2) {
        $script:tinyxml2src = $foundTinyxml2
        Info "发现 tinyxml2 源码: $foundTinyxml2（TINYXML2_FROM_SOURCE 直编进 fastdds）"
    } elseif (-not $env:CMAKE_PREFIX_PATH) {
        $problems += "源码目录未发现 tinyxml2 源码：请将 tinyxml2-*.zip 解压到 $srcdir\thirdparty\ 或 $srcdir 下" +
            "（需 <目录>\tinyxml2.h 与 tinyxml2.cpp），或设 CMAKE_PREFIX_PATH"
    }

    $sslOk = $false
    if ($opensslroot) {
        if (-not (Test-Path (Join-Path $opensslroot "include\openssl\ssl.h"))) {
            $problems += "--opensslroot 下无 include\openssl\ssl.h: $opensslroot"
        } else { $sslOk = $true }
    } elseif ($env:OPENSSL_ROOT_DIR -and (Test-Path (Join-Path $env:OPENSSL_ROOT_DIR "include\openssl\ssl.h"))) {
        $script:opensslroot = $env:OPENSSL_ROOT_DIR
        $sslOk = $true
    } else {
        $problems += "缺少 OpenSSL（SECURITY=ON 需要）：安装 Win64 OpenSSL（full 版）后用 " +
            "--opensslroot 指向安装目录，或设环境变量 OPENSSL_ROOT_DIR"
    }

    # ---- problems：进询问前硬报错（Linux 版同构） ----
    if ($problems.Count -gt 0) {
        Write-Host "[ERROR] 编译环境存在无法自动安装的问题:" -ForegroundColor Red
        foreach ($p in $problems) { Write-Host "  - $p" -ForegroundColor Red }
        Die "解决上述问题后重跑"
    }

    # ---- missing：询问 y/n 后自动安装（默认 n；非交互/EOF 同样不安装） ----
    if ($missing.Count -eq 0) {
        Info "编译环境检查通过（cmake $cmakeVer）"
        return
    }
    Warn "编译环境缺失以下依赖: $($missing -join ' ')"
    $ans = ""
    try { $ans = Read-Host "是否自动安装缺失的编译环境? (y/n，默认 n)" } catch { $ans = "" }
    if ($ans -ne "y" -and $ans -ne "Y") {
        Die "编译环境不完整。可手动安装后重跑（cmake/git/python/java 走 winget；swig 需 < 4.2；" +
            "asio/tinyxml2 源码放入源码目录即自动发现，openssl 用 --opensslroot 指定）"
    }

    Install-Missing $missing
    Confirm-EnvInstalled $missing

    Info "编译环境安装完成"
}

# ========== 自动安装（winget / choco；每步装完刷新本进程 PATH） ==========
# winget/choco 写的是注册表 PATH，本进程需重读使其生效——逐项刷新，
# 保证同一轮里先装好的工具对后续安装步骤立即可见
function Refresh-Path {
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" +
        [Environment]::GetEnvironmentVariable("Path", "User")
}

function Install-Missing {
    param([string[]]$items)
    $winget = Get-Command winget -ErrorAction SilentlyContinue
    $choco  = Get-Command choco  -ErrorAction SilentlyContinue
    $wingetArgs = @("install", "--accept-package-agreements", "--accept-source-agreements", "--silent")

    foreach ($it in $items) {
        switch -Wildcard ($it) {
            "cmake" {
                if (-not $winget) { Die "无 winget 可用，请手动安装 cmake >= 3.24 后重跑" }
                Info "winget 安装 cmake ..."
                & $winget.Source @wingetArgs --id Kitware.CMake -e
                if ($LASTEXITCODE -ne 0) { Die "cmake 自动安装失败，请手动安装后重跑" }
                Refresh-Path
            }
            "git" {
                if (-not $winget) { Die "无 winget 可用，请手动安装 git 后重跑" }
                Info "winget 安装 git ..."
                & $winget.Source @wingetArgs --id Git.Git -e
                if ($LASTEXITCODE -ne 0) { Die "git 自动安装失败，请手动安装后重跑" }
                Refresh-Path
            }
            "python" {
                if (-not $winget) { Die "无 winget 可用，请手动安装 Python 3 后重跑" }
                Info "winget 安装 Python 3.12 ..."
                & $winget.Source @wingetArgs --id Python.Python.3.12 -e
                if ($LASTEXITCODE -ne 0) { Die "Python 自动安装失败，请手动安装后重跑" }
                Refresh-Path
            }
            "java" {
                if (-not $winget) { Die "无 winget 可用，请手动安装 Java 17+ 后重跑" }
                Info "winget 安装 Temurin JDK 17 ..."
                & $winget.Source @wingetArgs --id EclipseAdoptium.Temurin.17.JDK -e
                if ($LASTEXITCODE -ne 0) { Die "Java 自动安装失败，请手动安装后重跑" }
                Refresh-Path
            }
            "swig" {
                if (-not $choco) { Die "swig 需 < 4.2（官方推荐 4.1；choco 包即 4.0.2 也可）且无 choco 可自动安装，" +
                    "请手动下载 swigwin-4.1.1 解压到源码目录（thirdparty\\ 或顶层）后重跑，或解压后加入 PATH" }
                Info "choco 安装 swig（choco 包即 4.0.2，满足 < 4.2）..."
                & $choco.Source install swig -y --no-progress
                if ($LASTEXITCODE -ne 0) { Die "swig 自动安装失败，请手动安装后重跑" }
                Refresh-Path
            }
        }
    }
}

# ========== 装完复核（Linux 版 command -v 复测的对应物） ==========
function Confirm-EnvInstalled {
    param([string[]]$items)
    $still = @()
    foreach ($it in $items) {
        switch -Wildcard ($it) {
            "cmake"  { if (-not (Get-Command cmake -ErrorAction SilentlyContinue)) { $still += "cmake" } }
            "git"    { if (-not (Get-Command git -ErrorAction SilentlyContinue))   { $still += "git" } }
            "swig"   { if (-not (Get-Command swig -ErrorAction SilentlyContinue))  { $still += "swig" } }
            "java"   {
                if (-not (Get-Command java -ErrorAction SilentlyContinue) -and -not $env:JAVA_HOME) { $still += "java" }
            }
            "python" {
                $py = Get-Command python -ErrorAction SilentlyContinue
                if (-not $py) { $py = Get-Command python3 -ErrorAction SilentlyContinue }
                if (-not $py) { $still += "python"; break }
                $pyInc = & $py.Source -c "import sysconfig; print(sysconfig.get_paths()['include'])"
                if (-not $pyInc -or -not (Test-Path (Join-Path $pyInc "Python.h"))) { $still += "python(缺 Python.h)" }
            }
        }
    }
    if ($still.Count -gt 0) {
        Die "以下依赖安装后仍不可用（可能需重开终端使 PATH 生效后重跑）: $($still -join ' ')"
    }
}

# 组装公共 CMake 注入项（按预检结果）
function Get-CmakeDeps {
    $deps = @()
    # 注意变量名是 Asio_INCLUDE_DIR（混合大小写）——Fast-DDS 的 FindAsio.cmake 只认它，
    # 全大写 ASIO_INCLUDE_DIR 会被 find_path 无视
    if ($asioinclude) { $deps += "-DAsio_INCLUDE_DIR=$(CMakePath $asioinclude)" }
    if ($opensslroot) { $deps += "-DOPENSSL_ROOT_DIR=$(CMakePath $opensslroot)" }
    if ($tinyxml2src) {
        $deps += "-DTINYXML2_FROM_SOURCE=ON"
        $deps += "-DTINYXML2_INCLUDE_DIR=$(CMakePath $tinyxml2src)"
        $deps += "-DTINYXML2_SOURCE_DIR=$(CMakePath $tinyxml2src)"
    }
    return $deps
}

# PS 5.1 特性：原生程序向 stderr 写任何内容（哪怕只是无害的 Warning）都会被包装成
# ErrorRecord，叠加 $ErrorActionPreference="Stop" 会立刻终止脚本（重定向 *> 也拦不住）。
# 原生调用统一在 EAP=Continue 下执行，成败由调用方检查 $LASTEXITCODE 显式判定
function Invoke-Native {
    param([scriptblock]$Body)
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try { & $Body } finally { $ErrorActionPreference = $prev }
}

# ========== 单个 CMake 包的编译安装（VS 多配置生成器） ==========
# 说明：
#   - VS 生成器经 -G/-A/-T 显式钉住；vendor 的 ExternalProject 内层构建无 -G，
#     靠导出的 CMAKE_GENERATOR/_PLATFORM/_TOOLSET 环境变量继承（Linux 版 CC/CXX 的等价物）
#   - 关闭 CMake 用户/系统包注册表，防止机器上已装的旧版 foonathan_memory/fastcdr 泄漏
function Build-Install {
    param([string]$Src, [string]$Name, [string]$Prefix, [string[]]$ExtraArgs = @())
    $buildDir = Join-Path $buildRoot $Name
    Info "==== 编译安装 $Name（MSVC $msvc x64，$jobs 线程）===="
    New-Item -ItemType Directory -Force -Path $buildDir | Out-Null

    # 引号必须加：未加引号的 token 内嵌 $() 子表达式会被 PS 5.1 拆成两个参数，
    # install 前缀会变成多余的位置参数被 cmake 忽略
    Invoke-Native {
        & cmake -S $Src -B $buildDir -G $script:vsGen -A x64 -T $toolsetSpec `
            "-DCMAKE_INSTALL_PREFIX=$(CMakePath $Prefix)" `
            -DCMAKE_FIND_USE_PACKAGE_REGISTRY=OFF `
            -DCMAKE_FIND_USE_SYSTEM_PACKAGE_REGISTRY=OFF `
            @ExtraArgs *> (Join-Path $buildRoot "$Name-configure.log")
    }
    if ($LASTEXITCODE -ne 0) { Die "$Name 配置失败，日志: $buildRoot\$Name-configure.log" }

    Invoke-Native {
        & cmake --build $buildDir --config Release --parallel $jobs `
            *> (Join-Path $buildRoot "$Name-build.log")
    }
    if ($LASTEXITCODE -ne 0) { Die "$Name 编译失败，日志: $buildRoot\$Name-build.log" }

    Invoke-Native {
        & cmake --install $buildDir --config Release `
            *> (Join-Path $buildRoot "$Name-install.log")
    }
    if ($LASTEXITCODE -ne 0) { Die "$Name 安装失败，日志: $buildRoot\$Name-install.log" }

    Info "==== $Name 完成 ===="
}

# ========== Fast-DDS-Gen（Java/Gradle，无 MSVC 编译） ==========
function Build-Gen {
    $genSrc = Join-Path $srcdir "Fast-DDS-Gen-$genVer"
    $genOut = Join-Path $outroot "$GenName\Fast-DDS-Gen-$genVer"

    Extract-Pkg "Fast-DDS-Gen-$genVer"
    Extract-Pkg "IDL-Parser-$idlParserVer"

    # gradle 依赖子模块源码 thirdparty/idl-parser（压缩包里是空目录），
    # 用 IDL-Parser 压缩包内容填充（与 Linux 版相同的填坑手法）
    $idlParserDir = Join-Path $genSrc "thirdparty\idl-parser"
    if (-not (Test-Path (Join-Path $idlParserDir "build.gradle"))) {
        Info "填充 gen 子模块: thirdparty/idl-parser <- IDL-Parser-$idlParserVer"
        if (Test-Path $idlParserDir) { Remove-Item -Recurse -Force $idlParserDir }
        Copy-Item (Join-Path $srcdir "IDL-Parser-$idlParserVer") $idlParserDir -Recurse
    }

    # build.gradle 的 submodulesUpdate 任务会执行 git submodule update --init；
    # 压缩包无 .git，先本地 init 一个空仓使该任务空跑通过
    if (-not (Test-Path (Join-Path $genSrc ".git"))) {
        Invoke-Native {
            & git -C $genSrc init -q
            & git -C $genSrc add -A
            & git -C $genSrc -c user.name=build_fastdds -c user.email=build@localhost `
                commit -qm "in-place source snapshot for offline build"
        }
    }

    if (-not (Test-Path (Join-Path $genSrc "share\fastddsgen\java\fastddsgen.jar"))) {
        Info "==== 构建 Fast-DDS-Gen（gradle，需 Java 17）===="
        $log = Join-Path $buildRoot "fastdds-gen-build.log"
        Push-Location $genSrc
        try {
            Invoke-Native { & .\gradlew.bat --no-daemon assemble *> $log }
            if ($LASTEXITCODE -ne 0) { Die "Fast-DDS-Gen 编译失败，日志: $log" }
        } finally { Pop-Location }
    }

    # 组装成 thirdparty 参考布局：scripts/ + share/fastddsgen/java/fastddsgen.jar
    # Windows 侧入口为 scripts/fastddsgen.bat（sh 包装脚本一并归档，便于 Git Bash 调用）
    New-Item -ItemType Directory -Force -Path `
        (Join-Path $genOut "share\fastddsgen\java"), (Join-Path $genOut "scripts\gen") | Out-Null
    foreach ($s in @("fastddsgen", "fastddsgen.bat", "fastddsgen.in")) {
        Copy-Item (Join-Path $genSrc "scripts\$s") (Join-Path $genOut "scripts") -Recurse -Force
    }
    New-Item -ItemType File -Force -Path (Join-Path $genOut "scripts\gen\.gitkeep") | Out-Null
    $rpcIdl = Join-Path $genOut "scripts\rpc.idl"
    if (-not (Test-Path $rpcIdl)) {
        Set-Content -Path $rpcIdl -Value "struct RPCString`n{`n    string s;`n};"
    }
    Copy-Item (Join-Path $genSrc "share\fastddsgen\java\fastddsgen.jar") `
        (Join-Path $genOut "share\fastddsgen\java") -Force

    Info "==== Fast-DDS-Gen 完成: $genOut ===="
}

# ========== 主流程 ==========
Test-Sources
Test-Env
New-Item -ItemType Directory -Force -Path $buildRoot | Out-Null

# vendor 的 ExternalProject 内层构建（无 -G）据此继承 VS 生成器/平台/工具集，
# 等价于 Linux 版的 CC/CXX 透传
$env:CMAKE_GENERATOR = $script:vsGen
$env:CMAKE_GENERATOR_PLATFORM = "x64"
$env:CMAKE_GENERATOR_TOOLSET = $toolsetSpec

# 中文 Windows（代码页 936）下 MSVC 会把无 BOM 的 UTF-8 源码按 GBK 猜测，触发 C4819，
# 而 Fast-DDS 把警告设为错误（C2220）直接编译失败。/utf-8 显式声明源码与执行字符集，
# 经 CL 环境变量注入所有 cl.exe 调用（vendor 内层/fastcdr/fastdds/python 包装/探测程序）
$env:CL = "/utf-8"

Info "基线版本: Fast-DDS $fastDdsVer / fastcdr $fastCdrVer / foonathan_memory_vendor $foonathanVer / python $pythonVer / gen $genVer"
Info "分代目录: $outroot\$GenName\"

# ---- C++ 库三件（安装进同一个 install 树） ----
# vendor 包需强制 vendored 构建：若机器上已装 foonathan_memory（其他前缀），
# vendor 会探测到并跳过内层构建，导致安装树缺 include/foonathan 等产物
Extract-Pkg "foonathan_memory_vendor-$foonathanVer"
Patch-VendorOffline

# 内层探测修正：中文 Windows 下 MSBuild 输出为 GBK，CMake 按 UTF-8 清洗捕获文本时会把
# "align_of" 首字母吞掉，导致 foonathan 的容器节点大小探测 FATAL_ERROR。
# 经 vendor 预留的 PATCH_COMMAND_STR 注入点，在内层解压后放宽其探测正则（兼容两种形态）
$gcnsFix = Join-Path $buildRoot "fix_gcns.cmake"
$gcnsFile = CMakePath (Join-Path $buildRoot "foonathan_memory_vendor\foo_mem-ext-prefix\src\foo_mem-ext\cmake\get_container_node_sizes.cmake")
Set-Content -Path $gcnsFix -Value @"
set(_f "$gcnsFile")
if(NOT EXISTS `${_f})
    return()
endif()
file(READ `${_f} _c)
string(REPLACE "align_of<" ".*_of<" _c "`${_c}")
string(REPLACE "node_size_of<" ".*_of<" _c "`${_c}")
file(WRITE `${_f} "`${_c}")
"@
$gcnsPatchArg = "-DPATCH_COMMAND_STR=PATCH_COMMAND;cmake;-P;$(CMakePath $gcnsFix)"

Build-Install (Join-Path $srcdir "foonathan_memory_vendor-$foonathanVer") `
    "foonathan_memory_vendor" $ddsInstall `
    @("-DCMAKE_POLICY_VERSION_MINIMUM=3.5", "-DFOONATHAN_MEMORY_FORCE_VENDORED_BUILD=ON", "-DBUILD_SHARED_LIBS=ON", $gcnsPatchArg)

Extract-Pkg "Fast-CDR-$fastCdrVer"
Build-Install (Join-Path $srcdir "Fast-CDR-$fastCdrVer") "fastcdr" $ddsInstall `
    @("-DCMAKE_POLICY_VERSION_MINIMUM=3.5")

Extract-Pkg "Fast-DDS-$fastDdsVer"
Build-Install (Join-Path $srcdir "Fast-DDS-$fastDdsVer") "fastdds" $ddsInstall `
    ((Get-CmakeDeps) + @("-DCMAKE_POLICY_VERSION_MINIMUM=3.5", "-DSECURITY=ON",
        "-DEPROSIMA_EXTRA_CMAKE_CXX_FLAGS=/utf-8"))

# ---- Python 绑定（依赖上面装好的 fastcdr/foonathan/fastdds）----
if (-not $skippython) {
    Extract-Pkg "Fast-DDS-python-$pythonVer"
    $pyArgs = @("-DCMAKE_PREFIX_PATH=$(CMakePath $ddsInstall)")
    if ($script:swigExe) { $pyArgs += "-DSWIG_EXECUTABLE=$script:swigExe" }
    Build-Install (Join-Path $srcdir "Fast-DDS-python-$pythonVer\fastdds_python") `
        "fastdds-python" $pyInstall $pyArgs
}

# ---- Gen（Java，不走 CMake） ----
Build-Gen

# ========== 产物校验 ==========
Info "输出根目录布局："
Get-ChildItem $outroot -Depth 2 -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName }

$libOk = Get-ChildItem (Join-Path $ddsInstall "lib") -Filter "fastdds*.lib" -ErrorAction SilentlyContinue
if ($libOk -and (Test-Path (Join-Path $ddsInstall "include\fastdds")) `
        -and (Test-Path (Join-Path $ddsInstall "share\fastdds\cmake"))) {
    Info "校验通过：Fast-DDS 安装树齐全（$GenName 代：$outroot\$GenName\）"
    $dlls = Get-ChildItem (Join-Path $ddsInstall "bin") -Filter "fastdds*.dll" -ErrorAction SilentlyContinue
    if ($dlls) { Info ("DLL: " + (($dlls | ForEach-Object Name) -join " ")) }
} else {
    Die "校验失败：Fast-DDS 安装树缺少关键产物，请检查 $buildRoot\*.log"
}

if (-not $skippython) {
    $pyInit = Get-ChildItem $pyInstall -Recurse -Filter "__init__.py" -ErrorAction SilentlyContinue |
        Where-Object { $_.DirectoryName -match "fastdds" } | Select-Object -First 1
    if ($pyInit) {
        $pyd = Get-ChildItem $pyInstall -Recurse -Filter "*.pyd" -ErrorAction SilentlyContinue | Select-Object -First 1
        Info "校验通过：Fast-DDS-python 绑定已生成（pyd: $($pyd.FullName)）"
    } else {
        Warn "Fast-DDS-python 产物不完整，请检查 $buildRoot\fastdds-python-*.log"
    }
}

if (Test-Path (Join-Path $outroot "$GenName\Fast-DDS-Gen-$genVer\share\fastddsgen\java\fastddsgen.jar")) {
    Info "校验通过：fastddsgen.jar 已生成（$GenName 代内）"
}

Info "完成。将 $GenName 代的产物覆盖 thirdparty 即可切换基线（整代自包含，可直接打包）："
Info "    Copy-Item $outroot\$GenName\Fast-DDS-$fastDdsVer $repoRoot\thirdparty\ -Recurse -Force"
Info "    Copy-Item $outroot\$GenName\Fast-DDS-python-$pythonVer $repoRoot\thirdparty\ -Recurse -Force"
Info "    Copy-Item $outroot\$GenName\Fast-DDS-Gen-$genVer $repoRoot\thirdparty\ -Recurse -Force"
Info "冒烟验证样例: thirdparty/test/（C++ hello_world 与 Python 绑定模块）"
