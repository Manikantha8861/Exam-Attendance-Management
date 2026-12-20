# Unexecuted. Verify requires separate read-only database authorization.
# Migrate additionally requires explicit approval for the isolated schema write.
param(
    [Parameter(Mandatory=$true)][ValidateSet('Verify','Migrate')][string]$Operation,
    [Parameter(Mandatory=$true)][ValidatePattern('^[a-f0-9]{64}$')][string]$PostgresContainerId,
    [Parameter(Mandatory=$true)][ValidatePattern('^sha256:[a-f0-9]{64}$')][string]$PostgresImageId,
    [Parameter(Mandatory=$true)][ValidatePattern('^sha256:[a-f0-9]{64}$')][string]$BackendImageId,
    [switch]$AuthorizeMigration
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'stage5-host-common.ps1')
$job = $null
$exitCode = 1
$phase = 'preflight'
$name = 'admiezo-stage5-browser-database-operation'

function Read-Evidence {
    $hostEvidence = @(& (Join-Path $PSScriptRoot 'inspect-postgres-host.ps1') -Phase PostStart `
        -ExpectedContainerId $PostgresContainerId -ExpectedImageId $PostgresImageId)
    if ($LASTEXITCODE -ne 0 -or $hostEvidence.Count -ne 1 -or $hostEvidence[0].Scope -cne 'HOST_METADATA_ONLY') {
        throw 'Host preflight did not produce evidence.'
    }
    $mountedProbe = @(Invoke-Stage5Docker @('exec','--user','postgres',$PostgresContainerId,
        'sha256sum','/opt/stage5/probe-pgdata-mount.sh'))
    if ($mountedProbe.Count -ne 1 -or $mountedProbe[0] -cne
        '8dc3ed2eec76cf86f5653874761d824270b8ca59b90bb1fe7a1912d1e8645e26  /opt/stage5/probe-pgdata-mount.sh') { throw 'Mounted probe does not match reviewed source.' }
    $probe = @(Invoke-Stage5Docker @('exec','--user','postgres',$PostgresContainerId,
        '/bin/sh','/opt/stage5/probe-pgdata-mount.sh',$PostgresContainerId))
    if ($probe.Count -ne 1 -or $probe[0] -cnotmatch '^([a-f0-9]{64}) ([0-9]{1,20}) ([0-9]{1,12})$' -or
        $Matches[1] -cne $PostgresContainerId) { throw 'Filesystem evidence incomplete.' }
    return [pscustomobject]@{
        Host = $hostEvidence[0]
        Cluster = $Matches[2]
        Started = $Matches[3]
    }
}

function Assert-SameEvidence($Before, $After) {
    if (($Before | ConvertTo-Json -Depth 5 -Compress) -cne ($After | ConvertTo-Json -Depth 5 -Compress)) {
        throw 'PostgreSQL instance or its host metadata changed.'
    }
}

try {
    if ($Operation -eq 'Migrate' -and -not $AuthorizeMigration) { throw 'Migration authorization is required.' }
    $null = Get-Stage5Project
    # The reviewed image IDs must come from the separately authorized build and
    # container creation record. No image is pulled and no tag is resolved here.
    $image = @(Invoke-Stage5Docker @('image','inspect','--format','{{.Id}}',$BackendImageId))
    if ($image.Count -ne 1 -or $image[0] -cne $BackendImageId) { throw 'Backend image mismatch.' }
    $evidence = Read-Evidence
    $watch = [Diagnostics.Stopwatch]::StartNew()
    $mounts = @()
    $passwordFile = 'db-password'
    if ($Operation -eq 'Migrate') { $passwordFile = 'db-migration-password' }
    $source = Get-Stage5SecretPath $passwordFile
    if ($source -match '[,"\r\n]') { throw 'Unsupported credential mount path.' }
    $mounts += @('--mount',"type=bind,source=$source,target=/run/secrets/stage5_db_credential,readonly")
    if ($Operation -eq 'Migrate') {
        $source = Get-Stage5SecretPath 'django-secret-key'
        if ($source -match '[,"\r\n]') { throw 'Unsupported Django secret path.' }
        $mounts += @('--mount',"type=bind,source=$source,target=/run/secrets/django_secret_key,readonly")
    }
    $phase = 'create'
    $argsCreate = @('create','--pull=never','--name',$name,
        '--label','com.admiezo.stage5.operation=database',
        '--network',"container:$PostgresContainerId",'--read-only','--cap-drop=ALL',
        '--security-opt=no-new-privileges','--log-driver=none','--restart=no',
        '--entrypoint','/usr/local/bin/python') + $mounts + @(
        $BackendImageId,'-I','-B','/opt/stage5/stage5-db-operation.py',
        $Operation.ToLowerInvariant(),$evidence.Cluster,$evidence.Started)
    $created = @(Invoke-Stage5Docker $argsCreate)
    if ($created.Count -ne 1 -or $created[0] -cnotmatch '^[a-f0-9]{64}$' -or $created[0] -ceq $PostgresContainerId) {
        throw 'Operation container ID unavailable.'
    }
    $job = $created[0]
    $phase = 'validate operation container'
    $jobFormat = '{"id":{{json .Id}},"name":{{json .Name}},"image":{{json .Image}},"mode":{{json .HostConfig.NetworkMode}},"ports":{{json .HostConfig.PortBindings}},"mounts":{{json .Mounts}},"readOnly":{{json .HostConfig.ReadonlyRootfs}},"entrypoint":{{json .Config.Entrypoint}},"cmd":{{json .Config.Cmd}}}'
    $jobMeta = (Invoke-Stage5Docker @('container','inspect','--format',$jobFormat,$job)) | ConvertFrom-Json
    $expectedCommand = @('-I','-B','/opt/stage5/stage5-db-operation.py',
        $Operation.ToLowerInvariant(),$evidence.Cluster,$evidence.Started)
    if ($jobMeta.id -cne $job -or $jobMeta.name -cne "/$name" -or $jobMeta.image -cne $BackendImageId -or
        $jobMeta.mode -cne "container:$PostgresContainerId" -or $jobMeta.readOnly -ne $true -or
        ($null -ne $jobMeta.ports -and @($jobMeta.ports.PSObject.Properties).Count) -or
        @($jobMeta.entrypoint).Count -ne 1 -or $jobMeta.entrypoint[0] -cne '/usr/local/bin/python' -or
        ($jobMeta.cmd -join ' ') -cne ($expectedCommand -join ' ')) {
        throw 'Unexpected one-shot container configuration.'
    }
    $expectedMounts = @{ '/run/secrets/stage5_db_credential' = (Get-Stage5SecretPath $passwordFile) }
    if ($Operation -eq 'Migrate') { $expectedMounts['/run/secrets/django_secret_key'] = Get-Stage5SecretPath 'django-secret-key' }
    if (@($jobMeta.mounts).Count -ne $expectedMounts.Count) { throw 'Unexpected one-shot mounts.' }
    foreach ($mount in $jobMeta.mounts) {
        if ($mount.Type -cne 'bind' -or $mount.RW -ne $false -or
            -not $expectedMounts.ContainsKey($mount.Destination) -or
            (Get-Stage5DockerSource $mount.Source) -cne $expectedMounts[$mount.Destination]) {
            throw 'Unexpected one-shot credential source.'
        }
        $expectedMounts.Remove($mount.Destination)
    }
    if ($expectedMounts.Count -ne 0) { throw 'One-shot credential mount missing.' }
    $phase = 'start'
    Assert-SameEvidence $evidence (Read-Evidence)
    if ($watch.Elapsed.TotalSeconds -gt 30) { throw 'Evidence expired before start.' }
    $null = Invoke-Stage5Docker @('start',$job)
    $limit = if ($Operation -eq 'Migrate') { 600 } else { 30 }
    $phase = 'wait'
    $watch.Restart()
    do {
        $state = @(Invoke-Stage5Docker @('container','inspect','--format','{{.State.Status}} {{.State.ExitCode}}',$job))
        if ($state.Count -ne 1) { throw 'Unexpected job state.' }
        if ($state[0] -ceq 'exited 0') { break }
        if ($state[0] -cne 'running 0') { throw 'Job stopped unexpectedly.' }
        if ($watch.Elapsed.TotalSeconds -ge $limit) { throw 'Job timed out.' }
        Start-Sleep -Seconds 1
    } while ($true)
    $phase = 'post-operation identity'
    Assert-SameEvidence $evidence (Read-Evidence)
    $exitCode = 0
} catch {
    [Console]::Error.WriteLine("Stage 5 operation halted in phase $phase. Do not retry automatically.")
} finally {
    if ($job) {
        try {
            # A full ID obtained from this create call is mandatory. Never remove
            # by name, detach PostgreSQL, or remove a network or volume.
            $target = @(Invoke-Stage5Docker @('container','inspect','--format',
                '{{.Id}} {{.Name}} {{index .Config.Labels "com.admiezo.stage5.operation"}} {{.State.Running}}',$job))
            if ($target.Count -ne 1 -or $target[0] -cnotmatch "^$job /$name database (true|false)$") {
                throw 'Cleanup target cannot be positively identified.'
            }
            if ($Matches[1] -ceq 'true') { $null = Invoke-Stage5Docker @('stop','--time','10',$job) }
            $null = Invoke-Stage5Docker @('rm',$job)
        } catch {
            $exitCode = 1
            [Console]::Error.WriteLine("Exact operation container $job requires operator review. No cleanup by name was attempted.")
        }
    }
}
if ($exitCode -eq 0) { Write-Output "Stage 5 $Operation completed for PostgreSQL container $PostgresContainerId. Operation ID $job." }
exit $exitCode
