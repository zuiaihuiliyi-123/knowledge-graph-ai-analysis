<#
  一键拉起「对外演示」：后端单端口 8000 + Cloudflare 隧道（http2）

  用法：
    1) 双击 scripts\start_public_demo.bat（推荐）
    2) powershell -NoProfile -ExecutionPolicy Bypass -File scripts\start_public_demo.ps1
    3) 无人值守：加 -Auto（自动结束占用 8000 的开发模式后端、不交互）
       失败快速验证：加 -Retries 1

  行为：
    - 若 8000 上已是“对外模式”后端（/ 返回 HTML），跳过启动；
    - 若 8000 上是开发模式后端（/ 返回 JSON），提示后可结束它并重启为 --public；
    - 启动 cloudflared Quick Tunnel（http2，带重试），等待注册成功后自动提取网址；
    - 网址复制到剪贴板，并写入 %USERPROFILE%\cloudflared\current_url.txt；
    - 已存在 cloudflared 进程时不重复启动，只显示当前网址。
#>
param(
  [switch]$Auto,
  [int]$Retries = 3
)

$ErrorActionPreference = 'Continue'
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$py = Join-Path $root '.venv\Scripts\python.exe'
$cfDir = Join-Path $env:USERPROFILE 'cloudflared'
$cf = Join-Path $cfDir 'cloudflared.exe'
$log = Join-Path $cfDir 'tunnel.log'
$urlFile = Join-Path $cfDir 'current_url.txt'
$repoStart = Join-Path $root 'start.py'
$apiUrl = 'https://api.trycloudflare.com/'

function Wait-Key { param([string]$msg = '按 Enter 退出')
  if (-not $Auto) { Read-Host $msg | Out-Null }
}

function Get-RootContentType {
  try {
    $r = Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:8000/' -TimeoutSec 3
    return [string]$r.Headers['Content-Type']
  } catch { return '' }
}

function Get-Port8000Process {
  try { return Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction Stop | Select-Object -First 1 }
  catch { return $null }
}

function Get-TunnelUrl {
  if (-not (Test-Path $log)) { return '' }
  $m = Select-String -Path $log -Pattern 'https://[a-z0-9-]+\.trycloudflare\.com' -ErrorAction SilentlyContinue | Select-Object -Last 1
  if ($m) { return $m.Matches[0].Value } else { return '' }
}

function Test-TunnelRegistered {
  if (-not (Test-Path $log)) { return $false }
  return [bool](Select-String -Path $log -Pattern 'Registered tunnel connection' -Quiet -ErrorAction SilentlyContinue)
}

function Test-TunnelApiFailed {
  if (-not (Test-Path $log)) { return $false }
  return [bool](Select-String -Path $log -Pattern 'failed to request quick Tunnel|context deadline exceeded' -Quiet -ErrorAction SilentlyContinue)
}

function Test-CloudflareApiReachable {
  try {
    # 能建立 TLS 并拿到 HTTP 响应（哪怕是 4xx）就说明 API 域名可达
    $null = Invoke-WebRequest -UseBasicParsing -Uri $apiUrl -Method Head -TimeoutSec 8
    return $true
  } catch {
    if ($_.Exception.Response) { return $true }
    return $false
  }
}

Write-Host '============================================================' -ForegroundColor Cyan
Write-Host '  课程知识图谱系统 - 对外演示一键启动' -ForegroundColor Cyan
Write-Host '============================================================' -ForegroundColor Cyan

if (-not (Test-Path $repoStart)) {
  Write-Host "[错误] 找不到 $repoStart，请确认脚本在仓库的 scripts 目录下。" -ForegroundColor Red
  Wait-Key; exit 1
}
if (-not (Test-Path $py)) {
  Write-Host "[错误] 找不到 Python 虚拟环境：$py" -ForegroundColor Red
  Write-Host '        请先按 README 准备环境，或手动执行 python start.py --public'
  Wait-Key; exit 1
}
if (-not (Test-Path $cf)) {
  Write-Host "[提示] 未在 $cf 找到 cloudflared，尝试使用 PATH 中的命令。"
  $cf = 'cloudflared'
}

# ---------- 已有隧道：不重复启动，直接显示当前网址 ----------
$existingCf = Get-Process cloudflared -ErrorAction SilentlyContinue
if ($existingCf) {
  $url = Get-TunnelUrl
  Write-Host '检测到 cloudflared 已在运行，不重复启动。' -ForegroundColor Yellow
  if ($url) {
    Set-Clipboard -Value $url
    $url | Set-Content -Path $urlFile -Encoding UTF8
    Write-Host ''
    Write-Host '==================== 当前对外访问地址 ====================' -ForegroundColor Green
    Write-Host "  $url"
    Write-Host '=========================================================' -ForegroundColor Green
    Write-Host '已复制到剪贴板。'
  } else {
    Write-Host '但日志里还没有可用网址，请查看已有的「Cloudflare 隧道」窗口。'
  }
  Wait-Key '按 Enter 退出'
  exit 0
}

# ---------- 8000 端口处理 ----------
$listen = Get-Port8000Process
if ($listen) {
  $ct = Get-RootContentType
  if ($ct -match 'text/html') {
    Write-Host '8000 上已是对外模式后端（返回 HTML），跳过后端启动。' -ForegroundColor Green
  } else {
    Write-Host "8000 被一个非对外模式的后端占用（/ 返回：$ct）。" -ForegroundColor Yellow
    Write-Host '它多半是开发模式（PyCharm 里的 uvicorn --reload），需要结束它才能切到 --public。'
    Write-Host "占用进程 PID：$($listen.OwningProcess)"
    $ans = if ($Auto) { 'Y' } else { Read-Host '是否结束该进程并继续？(Y/N)' }
    if ($ans -notmatch '^[Yy]') {
      Write-Host '已取消。你可以先手动关闭占用 8000 的后端，然后重新运行本脚本。'
      Wait-Key; exit 1
    }
    Stop-Process -Id $listen.OwningProcess -Force -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 2
  }
}

# ---------- 启动后端（若需要） ----------
if (-not (Get-Port8000Process)) {
  Write-Host ''
  Write-Host '[1/2] 启动后端（单端口 8000，同源托管前端）...' -ForegroundColor Cyan
  Start-Process -FilePath 'cmd.exe' -WorkingDirectory $root -ArgumentList '/k', "`"$py`" start.py --public --no-build --no-browser" | Out-Null
}

$ready = $false
for ($i = 0; $i -lt 40; $i++) {
  Start-Sleep -Seconds 2
  if ((Get-RootContentType) -match 'text/html') { $ready = $true; break }
}
if (-not $ready) {
  Write-Host '[错误] 后端 80 秒内未以对外模式就绪，请查看「KG 后端 8000」窗口里的报错。' -ForegroundColor Red
  Wait-Key; exit 1
}
Write-Host '后端已就绪（http://127.0.0.1:8000 返回前端页面）。' -ForegroundColor Green

# ---------- Cloudflare API 预检（快速判断是否能建隧道） ----------
Write-Host ''
Write-Host '[2/2] 检查 Cloudflare 隧道 API 连通性...' -ForegroundColor Cyan
if (-not (Test-CloudflareApiReachable)) {
  Write-Host '  [!] 当前网络访问 https://api.trycloudflare.com 超时。' -ForegroundColor Yellow
  Write-Host '      这是 Cloudflare 侧的 Quick Tunnel 创建接口，不通时无法分配 https 网址。'
  Write-Host '      常见原因：当前 WiFi/校园网/热点的网络策略屏蔽了 Cloudflare 的部分 IP。'
  Write-Host '      建议：换网络（例如手机热点/原来的 WiFi）后重试，或改用 cpolar / natapp 等国内穿透。'
} else {
  Write-Host '  API 可达。' -ForegroundColor Green
}

# ---------- 启动隧道（带重试） ----------
$url = ''
$registered = $false
$attemptOk = $false
for ($attempt = 1; $attempt -le [Math]::Max(1, $Retries); $attempt++) {
  Write-Host ''
  Write-Host ("启动 Cloudflare 隧道（第 {0}/{1} 次，http2）..." -f $attempt, [Math]::Max(1, $Retries)) -ForegroundColor Cyan
  if (Test-Path $log) { Remove-Item $log -Force -ErrorAction SilentlyContinue }

  # 注意：--logfile 用相对于 cloudflared 目录的文件名。
  # 若写成绝对路径且以引号结尾，cmd /k 会剥掉首尾引号导致命令解析失败。
  $tunnelCmd = Start-Process -FilePath 'cmd.exe' -WorkingDirectory $cfDir -ArgumentList '/k', "`"$cf`" tunnel --url http://127.0.0.1:8000 --protocol http2 --no-autoupdate --logfile tunnel.log" -PassThru
  $url = ''
  $registered = $false
  $apiFailed = $false
  for ($i = 0; $i -lt 30; $i++) {
    Start-Sleep -Seconds 2
    if (-not $url) { $url = Get-TunnelUrl }
    if (-not $registered) { $registered = Test-TunnelRegistered }
    if ($url -and $registered) { break }
    if (Test-TunnelApiFailed) { $apiFailed = $true; break }
    if (-not (Get-Process cloudflared -ErrorAction SilentlyContinue)) { break }
  }

  if ($url -and $registered) { $attemptOk = $true; break }

  Write-Host '  本次未成功，准备清理后重试...' -ForegroundColor Yellow
  if ($tunnelCmd) { taskkill /F /T /PID $tunnelCmd.Id 2>$null | Out-Null }
  Get-Process cloudflared -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
  if (Test-Path $log) {
    $tail = (Get-Content $log -Tail 4) -join "`n"
    if ($tail) { Write-Host $tail -ForegroundColor DarkGray }
  }
  if ($apiFailed) { Start-Sleep -Seconds 8 } else { Start-Sleep -Seconds 4 }
}

if ($attemptOk) {
  Set-Clipboard -Value $url
  $url | Set-Content -Path $urlFile -Encoding UTF8
  Write-Host ''
  Write-Host '==================== 对外访问地址 ====================' -ForegroundColor Green
  Write-Host "  $url"
  Write-Host '=====================================================' -ForegroundColor Green
  Write-Host '已复制到剪贴板，直接粘贴发给别人即可。' -ForegroundColor Green
  Write-Host ''
  Write-Host '说明：'
  Write-Host '  - 只要「KG 后端 8000」和「Cloudflare 隧道」两个窗口不关，网址就有效；'
  Write-Host '  - 重新启动隧道会分配新网址（本脚本会自动更新并复制）；'
  Write-Host "  - 网址也保存在：$urlFile"
} else {
  Write-Host ''
  Write-Host '==================== 启动失败 ====================' -ForegroundColor Red
  Write-Host '没有拿到 Cloudflare 域名。请按下面顺序排查：'
  Write-Host '  1) 当前网络是否屏蔽了 Cloudflare：换手机热点或原来的 WiFi 再跑一次；'
  Write-Host '  2) 查看本脚本上方“API 连通性”提示与「Cloudflare 隧道」窗口里的报错；'
  Write-Host '  3) 若长期不稳定，改用国内穿透（cpolar / natapp）或云服务器。'
  if (Test-Path $log) {
    Write-Host ''
    Write-Host '--- 隧道日志最后 10 行 ---'
    Get-Content $log -Tail 10
  }
}
Wait-Key '按 Enter 关闭本窗口（不影响已打开的后端窗口）'