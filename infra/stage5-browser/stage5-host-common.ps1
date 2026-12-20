# Shared by the Windows Stage 5 operator scripts. No commands run on import.
function Get-Stage5FinalPath([string]$Path) {
    if ($Path -notmatch '^[A-Za-z]:[\\/]' -or $Path.Substring(2).Contains(':')) {
        throw 'Only absolute local Windows paths are supported.'
    }
    if (-not ('Admiezo.Stage5Path' -as [type])) {
        Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
using System.Text;
using Microsoft.Win32.SafeHandles;

namespace Admiezo {
    public static class Stage5Path {
        [DllImport("kernel32.dll", ExactSpelling=true, CharSet=CharSet.Unicode, SetLastError=true)]
        private static extern SafeFileHandle CreateFileW(string path, uint access, uint share, IntPtr security, uint mode, uint flags, IntPtr template);

        [DllImport("kernel32.dll", ExactSpelling=true, CharSet=CharSet.Unicode, SetLastError=true)]
        private static extern uint GetFinalPathNameByHandleW(SafeFileHandle handle, StringBuilder path, uint size, uint flags);

        [StructLayout(LayoutKind.Sequential)]
        private struct FileInformation {
            public uint attributes, createdLow, createdHigh, accessedLow, accessedHigh;
            public uint writtenLow, writtenHigh, volume, sizeHigh, sizeLow, links, indexHigh, indexLow;
        }

        [DllImport("kernel32.dll", ExactSpelling=true, SetLastError=true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool GetFileInformationByHandle(SafeFileHandle handle, out FileInformation info);

        public static bool IsSingleLink(SafeFileHandle handle) {
            FileInformation info;
            return GetFileInformationByHandle(handle, out info) && info.links == 1;
        }

        public static string Resolve(string path) {
            using (var handle = CreateFileW(path, 0, 7, IntPtr.Zero, 3, 0x02000000, IntPtr.Zero)) {
                if (handle.IsInvalid) throw new InvalidOperationException("Windows path cannot be opened");
                var result = new StringBuilder(32768);
                var size = GetFinalPathNameByHandleW(handle, result, (uint)result.Capacity, 0);
                if (size == 0 || size >= result.Capacity) throw new InvalidOperationException("Windows path could not be resolved");
                return result.ToString();
            }
        }
    }
}
'@
    }
    if ($Path.Length -gt 3) { $Path = $Path.TrimEnd('\', '/') }
    $final = [Admiezo.Stage5Path]::Resolve($Path)
    if ($final -notmatch '^\\\\\?\\[A-Za-z]:\\') { throw 'Unsupported canonical path.' }
    $result = $final.Substring(4)
    if ($result.Substring(2).Contains(':')) { throw 'Alternate data streams are unsupported.' }
    if ($result.Length -gt 3) { $result = $result.TrimEnd('\') }
    return $result
}

function Test-Stage5Within([string]$Path, [string]$Root) {
    return $Path.Equals($Root, [StringComparison]::OrdinalIgnoreCase) -or
        $Path.StartsWith($Root.TrimEnd('\') + '\', [StringComparison]::OrdinalIgnoreCase)
}

function Get-Stage5Project {
    $approved = 'D:\ADMIEZO Attendance Management System'
    $actual = Get-Stage5FinalPath ([IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..')))
    if ($approved -cne $actual) { throw 'Unexpected canonical project directory.' }
    return $actual
}

function Get-Stage5SecretRoot {
    $project = Get-Stage5Project
    if (-not (Test-Path -LiteralPath $env:STAGE5_SECRETS_DIR -PathType Container)) {
        throw 'Stage 5 secret directory is unavailable.'
    }
    $root = Get-Stage5FinalPath $env:STAGE5_SECRETS_DIR
    if ((Test-Stage5Within $root $project) -or (Test-Stage5Within $project $root)) {
        throw 'Secret directory overlaps the project.'
    }
    return $root
}

function Get-Stage5SecretPath([string]$Name) {
    $root = Get-Stage5SecretRoot
    $path = Join-Path $root $Name
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { throw 'Required secret file is missing.' }
    if ((Get-Stage5FinalPath $path) -cne $path) { throw 'Secret file is not a direct canonical child.' }
    if (((Get-Item -LiteralPath $path -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
        throw 'Secret file is a reparse point.'
    }
    return $path
}

function Invoke-Stage5Docker([string[]]$Arguments, [int]$TimeoutSeconds = 30) {
    # Pin Docker Desktop's local Linux daemon and use Windows native argv
    # quoting, including JSON Go templates on Windows PowerShell 5.1.
    $start = New-Object System.Diagnostics.ProcessStartInfo
    $start.FileName = (Get-Command docker.exe -CommandType Application -ErrorAction Stop).Source
    $argv = @('--host','npipe:////./pipe/dockerDesktopLinuxEngine') + $Arguments
    $quoted = foreach ($arg in $argv) {
        '"' + (($arg -replace '(\\*)"', '$1$1\"') -replace '(\\+)$', '$1$1') + '"'
    }
    $start.Arguments = $quoted -join ' '
    $start.UseShellExecute = $false
    $start.CreateNoWindow = $true
    $start.RedirectStandardOutput = $true
    $start.RedirectStandardError = $true
    foreach ($name in @($start.EnvironmentVariables.Keys)) {
        if ($name -match '^(DOCKER_|COMPOSE_|BUILDKIT_|BUILDX_|STAGE5_SECRETS_DIR$)') {
            $start.EnvironmentVariables.Remove($name)
        }
    }
    # Compose interpolation receives only the canonical secret FILE directory,
    # never secret values. Caller validates snapshot and source paths first.
    if ($Arguments[0] -ceq 'compose') {
        $start.EnvironmentVariables['STAGE5_SECRETS_DIR'] = Get-Stage5SecretRoot
    }
    $process = [Diagnostics.Process]::Start($start)
    try {
        $stdout = $process.StandardOutput.ReadToEndAsync()
        $stderr = $process.StandardError.ReadToEndAsync()
        if (-not $process.WaitForExit($TimeoutSeconds * 1000)) {
            $process.Kill()
            throw 'Stage 5 Docker client timed out.'
        }
        if (-not $stdout.Wait(5000) -or -not $stderr.Wait(5000) -or $process.ExitCode -ne 0) {
            throw 'Stage 5 Docker command failed.'
        }
        return @($stdout.Result -split '\r?\n' | Where-Object { $_.Length -gt 0 })
    } finally {
        $process.Dispose()
    }
}

function Get-Stage5DockerSource([string]$Source) {
    if ($Source -match '^/(?:run/desktop/mnt/host|host_mnt)/([a-zA-Z])/(.+)$') {
        $segments = $Matches[2].Split('/')
        if (@($segments | Where-Object { $_ -in @('', '.', '..') -or $_ -match '[:\\]' }).Count) {
            throw 'Ambiguous Docker Desktop source.'
        }
        $Source = $Matches[1] + ':\' + ($segments -join '\')
    }
    return (Get-Stage5FinalPath $Source)
}

function Assert-Stage5Fingerprint([string]$Path, [string]$Expected) {
    if ((Get-Stage5FinalPath $Path) -cne $Path -or
        (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash -cne $Expected) {
        throw 'A reviewed Stage 5 input changed.'
    }
}

function Assert-Stage5BuildInputs([string]$Root) {
    $fingerprints = @{
        'infra\stage5-browser\compose.yaml' = '6377405AC08082E065B59EA2051698C7BB5EB14A7E847DF9EEB4D60649E27EA7'
        'infra\stage5-browser\Caddyfile' = '77CE02B935724EB9D15E1F0B3ED585F81C2FB154A977C99D9AB96568813FCE9C'
        'infra\stage5-browser\gunicorn.conf.py' = '939159AE130B9C8E00EA5629A1D9ABBA64D267F0C9C2F2F77105972C2D94DF8B'
        'infra\stage5-browser\backend-requirements.txt' = 'B8DF2B7CCFC7629691BB3BFE50E9284EAD2A68DD34991817AE342D13EF1DD7E3'
        'infra\stage5-browser\.dockerignore' = '6DEC7717BB53E0D88A29D9032E9DFC858FB37B21C3BAF7734786FEC55A05B44A'
        'infra\stage5-browser\stage5-db-operation.py' = 'E219DD7064BE07B9BEAD5D2E5A9EF4F9A1CF0D610D2955A738EB32F2122732B2'
        'infra\stage5-browser\probe-pgdata-mount.sh' = '8DC3ED2EEC76CF86F5653874761D824270B8CA59B90BB1FE7A1912D1E8645E26'
        'infra\stage5-browser\postgres-init-roles.sh' = 'A5F9793DB46E90B50C2B21BDD70757D49C695EA997C5BD6D17559CD525728E72'
        'backend\Dockerfile.stage5-browser' = '2A377CAC5B1434FE77D8C45CF7D5CF72CA7708D68E45AD2CBA679E75EF3CD441'
        'backend\Dockerfile.stage5-browser.dockerignore' = '7D0433CD7D806D0EDCB37ADB4171F501C72061C2BD22757BF3DE51C28ED578EA'
        'backend\requirements.txt' = '3F7AF4D50C08C581D01CA5AFD74AFC740238F56BB38C11D5007CFC55BE7CB258'
        'frontend\Dockerfile.stage5-browser' = 'A3EE9ECC6E497F3F82ED702B9B8938BA069B011EA3A30F730EAE2A2E177FAE3A'
        'frontend\Dockerfile.stage5-browser.dockerignore' = 'F767723B5CCAE5324BB25D3E7D6C8F666ADC7E5AE4580CEEB2CC609D9C861F81'
        'frontend\package.json' = '95E5D966EC7256FF3E926FC86A929569D75D4D8319D18EEEEF7CE4315CC737DB'
        'frontend\package-lock.json' = 'B02E538297432CAFB49D38783975EFF5143187431A782DF830E139D8098FA915'
        'frontend\next.config.ts' = 'FF4E4F9EFCCD4F5977348CD3FAED1F764FE43E1E4C310346B886547DD0AA70B5'
        'frontend\tsconfig.json' = 'A9CDA264A5B7337D2E72924D36AE628F1CE64025312EFA62356BA7D58B4911E1'
    }
    foreach ($entry in $fingerprints.GetEnumerator()) {
        Assert-Stage5Fingerprint (Join-Path $Root $entry.Key) $entry.Value
    }
}
