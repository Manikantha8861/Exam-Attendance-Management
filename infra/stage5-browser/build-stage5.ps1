# Authored only. Run exclusively after a separate build authorization.
# The source scan finishes before the Docker client is invoked.
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'stage5-host-common.ps1')
$snapshot = $null
$failure = $true
$handles = New-Object 'System.Collections.Generic.List[System.IO.FileStream]'
$buildLock = New-Object System.Threading.Mutex($false, 'Local\AdmiezoStage5Build')
$hasLock = $false
try {
    $hasLock = $buildLock.WaitOne(0)
    if (-not $hasLock) { throw 'Another Stage 5 build is active.' }
    $project = Get-Stage5Project
    $secrets = Get-Stage5SecretRoot
    $temp = Get-Stage5FinalPath ([IO.Path]::GetTempPath())
    $candidate = Join-Path $temp ('admiezo-stage5-build-' + [Guid]::NewGuid().ToString('N'))
    if ((Test-Stage5Within $candidate $project) -or (Test-Stage5Within $candidate $secrets) -or
        (Test-Path -LiteralPath $candidate)) { throw 'Unsafe build snapshot location.' }
    $null = New-Item -ItemType Directory -Path $candidate
    $snapshot = $candidate
    $validator = Join-Path $PSScriptRoot 'validate-build-contexts.ps1'
    $manifest = @(& $validator -StageRoot $snapshot)
    if ($LASTEXITCODE -ne 0 -or $manifest.Count -lt 2 -or
        $manifest[-1] -cne 'Stage 5 candidate build inputs passed the bounded policy scan.') {
        throw 'Build-input validation failed.'
    }
    $files = @{}
    $dirs = @{}
    foreach ($record in $manifest[0..($manifest.Count - 2)]) {
        $canonical = Get-Stage5FinalPath $record.Path
        if (-not (Test-Stage5Within $canonical $snapshot) -or $canonical -ceq $snapshot -or
            $files.ContainsKey($canonical) -or $record.Hash -cnotmatch '^[A-F0-9]{64}$') {
            throw 'Unexpected snapshot manifest entry.'
        }
        $files.Add($canonical, $record.Hash)
        $parent = [IO.Path]::GetDirectoryName($canonical)
        while ($parent -cne $snapshot) {
            $dirs[$parent] = $true
            $parent = [IO.Path]::GetDirectoryName($parent)
        }
    }
    # Do not load an ambient .env or compose override. Hold the opened files
    # for read sharing and compare the actual bytes with the scanner manifest.
    $emptyEnv = Join-Path $snapshot 'build.env.empty'
    $envFile = [IO.File]::Open($emptyEnv, [IO.FileMode]::CreateNew)
    $envFile.Dispose()
    $files.Add($emptyEnv, 'E3B0C44298FC1C149AFBF4C8996FB92427AE41E4649B934CA495991B7852B855')
    $pending = New-Object 'System.Collections.Generic.Stack[string]'
    $pending.Push($snapshot)
    while ($pending.Count) {
        $dir = $pending.Pop()
        foreach ($item in Get-ChildItem -LiteralPath $dir -Force) {
            $path = $item.FullName
            if (($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0 -or
                (Get-Stage5FinalPath $path) -cne $path) { throw 'Build snapshot path changed.' }
            if ($item.PSIsContainer) {
                if (-not $dirs.ContainsKey($path)) { throw 'Unexpected snapshot directory.' }
                $pending.Push($path)
                continue
            }
            if (-not $files.ContainsKey($path)) { throw 'Unexpected snapshot file.' }
            $handle = [IO.File]::Open($path, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::Read)
            $handles.Add($handle)
            if ((Get-FileHash -InputStream $handle -Algorithm SHA256).Hash -cne $files[$path]) {
                throw 'Snapshot bytes differ from the scanned input.'
            }
            $files.Remove($path)
        }
    }
    if ($files.Count -ne 0) { throw 'Validated snapshot file is missing.' }
    Assert-Stage5BuildInputs $project
    Assert-Stage5BuildInputs $snapshot
    $compose = Join-Path $snapshot 'infra\stage5-browser\compose.yaml'
    $null = Invoke-Stage5Docker @('compose','--project-name','admiezo-stage5-browser',
        '--env-file',$emptyEnv,'--file',$compose,'build','django','frontend') 1800
    $imageIds = @{}
    foreach ($service in @('django','frontend')) {
        $result = @(Invoke-Stage5Docker @('image','inspect','--format','{{.Id}}',"admiezo-stage5-browser-$service"))
        if ($result.Count -ne 1 -or $result[0] -cnotmatch '^sha256:[a-f0-9]{64}$') {
            throw 'Built image ID unavailable.'
        }
        $imageIds[$service] = $result[0]
    }
    $failure = $false
} catch {
    [Console]::Error.WriteLine('Stage 5 build gate failed. No automatic retry.')
} finally {
    foreach ($handle in $handles) { $handle.Dispose() }
    if ($snapshot) {
        try {
            if ((Get-Stage5FinalPath $snapshot) -cne $snapshot -or
                -not (Test-Stage5Within $snapshot $temp) -or
                [IO.Path]::GetFileName($snapshot) -cnotmatch '^admiezo-stage5-build-[a-f0-9]{32}$') {
                throw 'Snapshot path changed.'
            }
            $pending = New-Object 'System.Collections.Generic.Stack[string]'
            $pending.Push($snapshot)
            while ($pending.Count) {
                $dir = $pending.Pop()
                foreach ($entry in Get-ChildItem -LiteralPath $dir -Force) {
                    if (($entry.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) { throw 'Unexpected snapshot link.' }
                    if ($entry.PSIsContainer) { $pending.Push($entry.FullName) }
                }
            }
            Remove-Item -LiteralPath $snapshot -Recurse
        } catch {
            $failure = $true
            [Console]::Error.WriteLine('Stage 5 build snapshot cleanup stopped. Review the exact snapshot securely.')
        }
    }
    if ($hasLock) { $buildLock.ReleaseMutex() }
    $buildLock.Dispose()
}
if ($failure) { exit 1 }
Write-Output "Stage 5 Django image ID $($imageIds['django'])"
Write-Output "Stage 5 frontend image ID $($imageIds['frontend'])"
exit 0
