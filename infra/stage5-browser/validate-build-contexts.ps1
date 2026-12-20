# Source scan only. With StageRoot, write exactly the bytes that passed scanning
# into a fresh private build snapshot. Never copy external secret files.
param([string]$StageRoot)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'stage5-host-common.ps1')
$script:scanLocation = 'Stage 5 build contexts'
$script:scanCategory = 'Configuration or path'

function Assert-DirectPath($FullName) {
    $item = Get-Item -LiteralPath $FullName -Force
    if (($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0 -or
        (Get-Stage5FinalPath $FullName) -cne $FullName) { throw 'Path alias or reparse point.' }
}

function Get-ScannedBytes([string]$File, [string]$RelativePath) {
    Assert-DirectPath $File
    # Do not print arbitrary filenames: a suspect filename can itself contain a credential.
    if ($RelativePath -match '(?i)(^|/)(?:\.env[^/]*|\.git|\.ssh|\.aws|\.gnupg|\.npmrc|\.pypirc|secrets?|credentials[^/]*|private|media|uploads?)(/|$)' -or
        $RelativePath -match '(?i)\.(pem|key|pfx|p12|p8|crt|cer|der|db|sqlite3?|dump|sql|bak)$') {
        throw 'Sensitive filename or path in a candidate build input.'
    }
    $stream = [IO.File]::Open($File, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::Read)
    try {
        if (-not [Admiezo.Stage5Path]::IsSingleLink($stream.SafeFileHandle)) { throw 'Unresolved hard-link identity.' }
        if ($stream.Length -gt 4194304) { throw 'Oversized candidate build input.' }
        $bytes = New-Object byte[] ([int]$stream.Length)
        $offset = 0
        while ($offset -lt $bytes.Length) {
            $read = $stream.Read($bytes, $offset, $bytes.Length - $offset)
            if ($read -le 0) { throw 'Candidate changed while reading.' }
            $offset += $read
        }
        if ($stream.ReadByte() -ne -1) { throw 'Candidate changed while reading.' }
        Assert-DirectPath $File
    } finally {
        $stream.Dispose()
    }
    if ($bytes.Length -ge 4) {
        $magic = [BitConverter]::ToString($bytes, 0, 4)
        if ($magic -in @('50-4B-03-04','7F-45-4C-46','89-50-4E-47','25-50-44-46','53-51-4C-69')) {
            throw 'Binary archive, document, image or database signature in candidate.'
        }
    }
    $utf8 = New-Object System.Text.UTF8Encoding($false, $true)
    $content = $utf8.GetString($bytes)
    if ($content -match '[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]') { throw 'Binary or control bytes in candidate.' }
    $pem = '-----' + 'BEGIN (?:[A-Z0-9 ]*PRIVATE KEY|CERTIFICATE(?: REQUEST)?)-----'
    $token = '(?:AKIA|ASIA)[A-Z0-9]{16}|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|xox[baprs]-[A-Za-z0-9-]{12,}'
    $uri = '(?i)(?:postgres(?:ql)?|mysql|redis|amqps?|https?)://[^/\s:@]+:[^/\s@]+@'
    $literal = '(?im)\b(?:postgres_password|db_password|django_secret_key|api[_-]?key|access[_-]?token|client[_-]?secret|totp_encryption_key)\b\s*["'']?\s*[:=]\s*["''][^"''\r\n]{12,}["'']'
    if ($content -match $pem -or $content -cmatch $token -or $content -match $uri -or $content -match $literal) {
        throw 'Potential secret content in a candidate build input.'
    }
    return ,$bytes
}

function Copy-Stage5Input([string]$File, [string]$Context, [string]$RelativePath) {
    $script:scanLocation = "$Context/[redacted candidate]"
    $script:scanCategory = 'Build content'
    # Only publish a candidate path with ordinary source-name components. A
    # suspicious path is redacted and never printed with a raw exception.
    if ($RelativePath -match '^[a-zA-Z0-9_.()\[\]/-]+$' -and
        $RelativePath -notmatch '(?i)password|fernet|credential|secret|[A-Za-z0-9_]{36,}|\.env') {
        $script:scanLocation = "$Context/$RelativePath"
    }
    $bytes = Get-ScannedBytes $File $RelativePath
    $script:scanLocation = $Context
    $script:scanCategory = 'Snapshot or path'
    if ($StageRoot) {
        $destination = Join-Path (Join-Path $StageRoot $Context) $RelativePath
        $null = [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($destination))
        $output = [IO.File]::Open($destination, [IO.FileMode]::CreateNew)
        try { $output.Write($bytes, 0, $bytes.Length) } finally { $output.Dispose() }
        $sha = [Security.Cryptography.SHA256]::Create()
        try { $digest = [BitConverter]::ToString($sha.ComputeHash([byte[]]$bytes)).Replace('-', '') }
        finally { $sha.Dispose() }
        [pscustomobject]@{ Path = $destination; Hash = $digest }
    }
}

function Copy-Stage5SourceTree([string]$Root, [string]$Context, [string]$RelativePath, [string[]]$Extensions) {
    $dir = Join-Path $Root $RelativePath
    Assert-DirectPath $dir
    foreach ($item in Get-ChildItem -LiteralPath $dir -Force) {
        $relative = "$RelativePath/$($item.Name)"
        if ($item.Name -notmatch '^[A-Za-z0-9_.()\[\]-]+$') { throw 'Unsupported source entry name.' }
        Assert-DirectPath $item.FullName
        if ($item.PSIsContainer) {
            if ($Context -ceq 'backend' -and $item.Name -ceq '__pycache__') { continue }
            if ($item.Name -match '^\.|^(?:secrets?|credentials.*|private|media|uploads?|node_modules)$') {
                throw 'Unexpected source directory.'
            }
            Copy-Stage5SourceTree $Root $Context $relative $Extensions
        } else {
            if ($item.Extension -cnotin $Extensions -or $item.Name.StartsWith('.')) { throw 'Unreviewed source file type.' }
            Copy-Stage5Input $item.FullName $Context $relative
        }
    }
}

try {
    $project = Get-Stage5Project
    $secrets = Get-Stage5SecretRoot
    $contexts = @('backend', 'frontend', 'infra/stage5-browser')
    foreach ($context in $contexts) {
        $path = Join-Path $project ($context -replace '/', '\')
        Assert-DirectPath $path
        if (-not (Test-Stage5Within $path $project) -or (Test-Stage5Within $secrets $path) -or
            (Test-Stage5Within $path $secrets)) { throw 'Unexpected context overlap.' }
    }
    if ($StageRoot) {
        $StageRoot = [IO.Path]::GetFullPath($StageRoot)
        Assert-DirectPath $StageRoot
        if ((Test-Stage5Within $StageRoot $project) -or (Test-Stage5Within $StageRoot $secrets) -or
            (Test-Stage5Within $secrets $StageRoot) -or (Test-Stage5Within $project $StageRoot) -or
            @(Get-ChildItem -LiteralPath $StageRoot -Force).Count -ne 0) {
            throw 'Build snapshot must be empty and outside project and secret directories.'
        }
    }

    Assert-Stage5BuildInputs $project
    $rootFiles = @{
        backend = @('Dockerfile.stage5-browser','Dockerfile.stage5-browser.dockerignore','requirements.txt','manage.py')
        frontend = @('Dockerfile.stage5-browser','Dockerfile.stage5-browser.dockerignore','package.json','package-lock.json',
            'tsconfig.json','next.config.ts','next-env.d.ts')
        'infra/stage5-browser' = @('.dockerignore','compose.yaml','backend-requirements.txt',
            'gunicorn.conf.py','stage5-db-operation.py','Caddyfile','postgres-init-roles.sh','probe-pgdata-mount.sh')
    }
    foreach ($context in $contexts) {
        $root = Join-Path $project $context
        foreach ($leaf in $rootFiles[$context]) {
            # Required exact inputs include the reviewed .dockerignore.
            Copy-Stage5Input (Join-Path $root $leaf) $context $leaf
        }
    }
    foreach ($tree in @('apps','attendance_core')) {
        Copy-Stage5SourceTree (Join-Path $project 'backend') 'backend' $tree @('.py')
    }
    Copy-Stage5SourceTree (Join-Path $project 'frontend') 'frontend' 'src' @('.ts','.tsx','.css')
    Assert-Stage5BuildInputs $project
    if ($StageRoot) { Assert-Stage5BuildInputs $StageRoot }
    Write-Output 'Stage 5 candidate build inputs passed the bounded policy scan.'
    exit 0
} catch {
    # Diagnostics are selected locally. Never echo a raw exception or match.
    [Console]::Error.WriteLine("$script:scanLocation | $script:scanCategory | Candidate or reviewed configuration failed validation.")
    exit 1
}
