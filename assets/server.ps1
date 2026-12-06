# 《千图拼一帧：把 2026 拼成你》PowerShell 零依赖本地服务 v3 (真·千图离线版)
$ErrorActionPreference = "SilentlyContinue"
$baseDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$exts = @(".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".avif")
$heicExts = @(".heic", ".heif")
$audioExts = @(".mp3", ".wav", ".ogg", ".m4a", ".aac", ".flac")
$mainStems = @("main", "hero", "cover", "主图", "主合照", "合照")

function Get-MimeType($path) {
    switch ([System.IO.Path]::GetExtension($path).ToLower()) {
        ".html"  { return "text/html; charset=utf-8" }
        ".js"    { return "application/javascript; charset=utf-8" }
        ".mjs"   { return "application/javascript; charset=utf-8" }
        ".wasm"  { return "application/wasm" }
        ".woff2" { return "font/woff2" }
        ".task"   { return "application/octet-stream" }
        ".tflite" { return "application/octet-stream" }
        ".css"   { return "text/css; charset=utf-8" }
        ".json" { return "application/json; charset=utf-8" }
        ".jpg"  { return "image/jpeg" }
        ".jpeg" { return "image/jpeg" }
        ".png"  { return "image/png" }
        ".webp" { return "image/webp" }
        ".gif"  { return "image/gif" }
        ".bmp"  { return "image/bmp" }
        ".avif" { return "image/avif" }
        ".svg"  { return "image/svg+xml" }
        ".mp3"  { return "audio/mpeg" }
        ".wav"  { return "audio/wav" }
        ".ogg"  { return "audio/ogg" }
        ".m4a"  { return "audio/mp4" }
        ".aac"  { return "audio/aac" }
        ".flac" { return "audio/flac" }
        default { return "application/octet-stream" }
    }
}

function Encode-RelUrl($relPath) {
    $parts = ($relPath -replace '\\', '/') -split '/'
    return (($parts | ForEach-Object { [System.Uri]::EscapeDataString($_) }) -join '/')
}

function Get-SmartFileDate($fileInfo) {
    $stem = [System.IO.Path]::GetFileNameWithoutExtension($fileInfo.Name)
    if ($stem -match '(?<!\d)(20\d{2})[-._/]?(0[1-9]|1[0-2])[-._/]?(0[1-9]|[12]\d|3[01])(?!\d)') {
        return "$($Matches[1]).$($Matches[2]).$($Matches[3])"
    }
    if ($stem -match '(?<!\d)(1[5-9]\d{11})(?!\d)') {
        try {
            $dt = [DateTimeOffset]::FromUnixTimeMilliseconds([int64]$Matches[1]).LocalDateTime
            if ($dt.Year -ge 2015 -and $dt.Year -le 2035) { return $dt.ToString("yyyy.MM.dd") }
        } catch { }
    }
    return $fileInfo.LastWriteTime.ToString("yyyy.MM.dd")
}

function Get-LocalBgm {
    $rootAudio = Get-ChildItem -Path $baseDir -File | Where-Object { $audioExts -contains $_.Extension.ToLower() -and -not $_.Name.StartsWith('.') } | Sort-Object Name | Select-Object -First 1
    if ($rootAudio) {
        return @{
            url  = Encode-RelUrl $rootAudio.Name
            name = [System.IO.Path]::GetFileNameWithoutExtension($rootAudio.Name)
        }
    }
    $bgmDir = Join-Path $baseDir "bgm"
    if (Test-Path $bgmDir) {
        $dirAudio = Get-ChildItem -Path $bgmDir -File | Where-Object { $audioExts -contains $_.Extension.ToLower() -and -not $_.Name.StartsWith('.') } | Sort-Object Name | Select-Object -First 1
        if ($dirAudio) {
            return @{
                url  = Encode-RelUrl ("bgm/" + $dirAudio.Name)
                name = [System.IO.Path]::GetFileNameWithoutExtension($dirAudio.Name)
            }
        }
    }
    return $null
}

function Get-ManifestJson {
    $mainObj = $null
    $heicCount = 0
    $mainDir = Join-Path $baseDir "main"
    if (Test-Path $mainDir) {
        $mainFile = Get-ChildItem -Path $mainDir -File | Where-Object { $exts -contains $_.Extension.ToLower() -and -not $_.Name.StartsWith('.') } | Sort-Object Name | Select-Object -First 1
        if ($mainFile) {
            $mainObj = @{
                url    = Encode-RelUrl ("main/" + $mainFile.Name)
                name   = $mainFile.Name
                date   = Get-SmartFileDate $mainFile
                source = "main_folder"
            }
        }
    }

    $photoList = @()

    # Check loose root images
    $rootFiles = Get-ChildItem -Path $baseDir -File | Where-Object { -not $_.Name.StartsWith('.') } | Sort-Object LastWriteTime
    foreach ($f in $rootFiles) {
        $ext = $f.Extension.ToLower()
        if ($heicExts -contains $ext) { $heicCount++; continue }
        if ($exts -notcontains $ext) { continue }
        $stem = [System.IO.Path]::GetFileNameWithoutExtension($f.Name).ToLower()
        if (-not $mainObj -and ($mainStems -contains $stem)) {
            $mainObj = @{
                url    = Encode-RelUrl $f.Name
                name   = $f.Name
                date   = Get-SmartFileDate $f
                source = "named_main"
            }
        } else {
            $photoList += @{
                url  = Encode-RelUrl $f.Name
                name = [System.IO.Path]::GetFileNameWithoutExtension($f.Name)
                date = Get-SmartFileDate $f
            }
        }
    }

    # Scan photos/ recursively
    $photosDir = Join-Path $baseDir "photos"
    if (Test-Path $photosDir) {
        $files = Get-ChildItem -Path $photosDir -File -Recurse | Where-Object { -not $_.Name.StartsWith('.') } | Sort-Object LastWriteTime
        foreach ($f in $files) {
            $ext = $f.Extension.ToLower()
            if ($heicExts -contains $ext) { $heicCount++; continue }
            if ($exts -notcontains $ext) { continue }
            $rel = $f.FullName.Substring($baseDir.Length).TrimStart('\', '/')
            $stem = [System.IO.Path]::GetFileNameWithoutExtension($f.Name).ToLower()
            $item = @{
                url  = Encode-RelUrl $rel
                name = [System.IO.Path]::GetFileNameWithoutExtension($f.Name)
                date = Get-SmartFileDate $f
            }
            if (-not $mainObj -and ($mainStems -contains $stem)) {
                $mainObj = @{
                    url    = $item.url
                    name   = $f.Name
                    date   = $item.date
                    source = "named_main"
                }
            }
            $photoList += $item
        }
    }

    $photoList = @($photoList | Sort-Object { $_.date })

    $obj = @{
        mode      = "local_server"
        version   = 3
        main      = $mainObj
        photos    = $photoList
        count     = $photoList.Count
        heicCount = $heicCount
        bgm       = Get-LocalBgm
        scannedAt = [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()
    }
    return ($obj | ConvertTo-Json -Depth 4 -Compress)
}

$port = 8765
$listener = $null
for ($p = 8765; $p -lt 8800; $p++) {
    try {
        $tryListener = New-Object System.Net.Sockets.TcpListener([System.Net.IPAddress]::Loopback, $p)
        $tryListener.Start()
        $listener = $tryListener
        $port = $p
        break
    } catch { }
}

if (-not $listener) {
    Write-Host "无法绑定本地端口，请检查防火墙设置。"
    Read-Host "按回车退出"
    exit 1
}

$url = "http://127.0.0.1:$port/"
Write-Host "============================================================"
Write-Host "  《千图拼一帧：把 2026 拼成你》本地服务 v3 (真·千图离线版)"
Write-Host "  访问地址: $url"
Write-Host "  只需把照片放进 photos/，可选放 bgm.mp3 在根目录！关闭本窗口停止。"
Write-Host "============================================================"

Start-Process $url

try {
    while ($true) {
        $client = $listener.AcceptTcpClient()
        $stream = $client.GetStream()
        $stream.ReadTimeout = 3000
        $reader = New-Object System.IO.StreamReader($stream, [System.Text.Encoding]::ASCII, $false, 4096, $true)
        $reqLine = $reader.ReadLine()
        if ([string]::IsNullOrEmpty($reqLine)) {
            $client.Close()
            continue
        }
        while ($true) {
            $line = $reader.ReadLine()
            if ([string]::IsNullOrEmpty($line)) { break }
        }

        $parts = $reqLine -split ' '
        $rawPath = if ($parts.Length -ge 2) { $parts[1] } else { "/" }
        $pathOnly = ($rawPath -split '\?')[0]
        $decodedPath = [System.Uri]::UnescapeDataString($pathOnly)

        $status = "200 OK"
        $mime = "text/plain; charset=utf-8"
        [byte[]]$body = [byte[]]@()

        if ($decodedPath -eq "/api/manifest") {
            $json = Get-ManifestJson
            $body = [System.Text.Encoding]::UTF8.GetBytes($json)
            $mime = "application/json; charset=utf-8"
        } else {
            if ($decodedPath -eq "/") { $decodedPath = "/index.html" }
            $safeRel = $decodedPath.TrimStart('/') -replace '/', '\'
            $fullPath = [System.IO.Path]::GetFullPath((Join-Path $baseDir $safeRel))
            if ($fullPath.StartsWith($baseDir, [System.StringComparison]::OrdinalIgnoreCase) -and (Test-Path $fullPath -PathType Leaf)) {
                $body = [System.IO.File]::ReadAllBytes($fullPath)
                $mime = Get-MimeType $fullPath
            } else {
                $status = "404 Not Found"
                $body = [System.Text.Encoding]::UTF8.GetBytes("Not Found")
            }
        }

        $headerStr = "HTTP/1.1 $status`r`nContent-Type: $mime`r`nContent-Length: $($body.Length)`r`nAccess-Control-Allow-Origin: *`r`nCache-Control: no-cache`r`nConnection: close`r`n`r`n"
        $headerBytes = [System.Text.Encoding]::ASCII.GetBytes($headerStr)
        $stream.Write($headerBytes, 0, $headerBytes.Length)
        if ($body.Length -gt 0) {
            $stream.Write($body, 0, $body.Length)
        }
        $stream.Flush()
        $client.Close()
    }
} finally {
    $listener.Stop()
}
