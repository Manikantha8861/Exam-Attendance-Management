# Authored only. This script checks metadata, not a filesystem or a database.
param(
    [Parameter(Mandatory=$true)][ValidateSet('PreStart','PostStart')][string]$Phase,
    [ValidatePattern('^[a-f0-9]{64}$')][string]$ExpectedContainerId,
    [ValidatePattern('^sha256:[a-f0-9]{64}$')][string]$ExpectedImageId
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'stage5-host-common.ps1')
try {
    $projectRoot = Get-Stage5Project
    $project = 'admiezo-stage5-browser'
    $service = 'postgres'
    $name = "$project-$service-1"
    $network = "${project}_database"
    $compose = Join-Path $PSScriptRoot 'compose.yaml'
    Assert-Stage5Fingerprint $compose '6377405AC08082E065B59EA2051698C7BB5EB14A7E847DF9EEB4D60649E27EA7'
    Assert-Stage5Fingerprint (Join-Path $PSScriptRoot 'postgres-init-roles.sh') 'A5F9793DB46E90B50C2B21BDD70757D49C695EA997C5BD6D17559CD525728E72'
    Assert-Stage5Fingerprint (Join-Path $PSScriptRoot 'probe-pgdata-mount.sh') '8DC3ED2EEC76CF86F5653874761D824270B8CA59B90BB1FE7A1912D1E8645E26'
    if ($Phase -eq 'PreStart') {
        Write-Output 'Static Compose fingerprint matches. Isolation has not been checked.'
        exit 0
    }
    if (-not $ExpectedContainerId -or -not $ExpectedImageId) { throw 'Expected immutable IDs required.' }
    $listed = @(Invoke-Stage5Docker @('ps','-a','--no-trunc',
        '--filter',"label=com.docker.compose.project=$project",
        '--filter',"label=com.docker.compose.service=$service",'--format','{{.ID}} {{.Names}}'))
    if ($listed.Count -ne 1 -or $listed[0] -cne "$ExpectedContainerId $name") {
        throw 'Missing, duplicate or replaced PostgreSQL container.'
    }
    $format = '{"Id":{{json .Id}},"Name":{{json .Name}},"ImageRef":{{json .Config.Image}},"ImageId":{{json .Image}},"Labels":{{json .Config.Labels}},"State":{{json .State.Status}},"StartedAt":{{json .State.StartedAt}},"Entrypoint":{{json .Config.Entrypoint}},"Cmd":{{json .Config.Cmd}},"PGDATA":"{{range .Config.Env}}{{if eq (index (split . "=") 0) "PGDATA"}}{{if eq . "PGDATA=/var/lib/postgresql/data/pgdata"}}1{{else}}0{{end}}{{end}}{{end}}","Host":{{json .HostConfig.NetworkMode}},"PidMode":{{json .HostConfig.PidMode}},"Privileged":{{json .HostConfig.Privileged}},"PublishAll":{{json .HostConfig.PublishAllPorts}},"Bindings":{{json .HostConfig.PortBindings}},"Ports":{{json .NetworkSettings.Ports}},"Networks":{{json .NetworkSettings.Networks}},"Mounts":{{json .Mounts}},"Tmpfs":{{json .HostConfig.Tmpfs}}}'
    $m = (Invoke-Stage5Docker @('container','inspect','--format',$format,$ExpectedContainerId)) | ConvertFrom-Json
    if ($m.Id -cne $ExpectedContainerId -or $m.Name -cne "/$name" -or
        $m.ImageRef -cne 'postgres:16.16' -or $m.ImageId -cne $ExpectedImageId -or
        $m.State -cne 'running' -or -not $m.StartedAt -or $m.PGDATA -cne '1' -or
        @($m.Entrypoint).Count -ne 1 -or $m.Entrypoint[0] -cne 'docker-entrypoint.sh' -or
        @($m.Cmd).Count -ne 1 -or $m.Cmd[0] -cne 'postgres' -or
        $m.Labels.'com.docker.compose.project' -cne $project -or
        $m.Labels.'com.docker.compose.service' -cne $service -or
        $m.Labels.'com.docker.compose.container-number' -cne '1' -or
        $m.Labels.'com.docker.compose.oneoff' -ne 'false') {
        throw 'PostgreSQL identity or service configuration mismatch.'
    }
    if ($m.Privileged -or $m.PidMode -or $m.Host -cne $network -or $m.PublishAll -or
        ($null -ne $m.Bindings -and @($m.Bindings.PSObject.Properties).Count)) {
        throw 'Unexpected host configuration.'
    }
    if ($null -eq $m.Ports) { throw 'Missing port inspection metadata.' }
    foreach ($port in $m.Ports.PSObject.Properties) {
        if ($null -ne $port.Value -and @($port.Value).Count) { throw 'Unexpected published port.' }
    }
    $networks = @($m.Networks.PSObject.Properties)
    if ($networks.Count -ne 1 -or $networks[0].Name -cne $network) { throw 'Unexpected network attachment.' }
    $endpoint = $networks[0].Value
    $netId = $endpoint.NetworkID
    $ip = $null
    if ($netId -cnotmatch '^[a-f0-9]{64}$' -or
        -not [Net.IPAddress]::TryParse($endpoint.IPAddress, [ref]$ip) -or
        $ip.AddressFamily -ne [Net.Sockets.AddressFamily]::InterNetwork -or
        [Net.IPAddress]::IsLoopback($ip)) { throw 'Invalid network identity or address.' }
    $n = (Invoke-Stage5Docker @('network','inspect','--format','{{json .}}',$netId)) | ConvertFrom-Json
    if ($n.Id -cne $netId -or $n.Name -cne $network -or $n.Internal -ne $true -or
        $n.Driver -cne 'bridge' -or $n.Labels.'com.docker.compose.project' -cne $project -or
        $n.Labels.'com.docker.compose.network' -cne 'database') { throw 'Unexpected network identity.' }
    # This workflow permits only PostgreSQL. The one-shot process shares its
    # namespace and does not create an additional Docker network endpoint.
    $peers = @($n.Containers.PSObject.Properties)
    if ($peers.Count -ne 1 -or $peers[0].Name -cne $ExpectedContainerId -or
        $peers[0].Value.Name -cne $name -or
        ($peers[0].Value.IPv4Address -split '/')[0] -cne $endpoint.IPAddress) {
        throw 'Unexpected peer or address on the private database network.'
    }
    $expectedMounts = @{
        '/docker-entrypoint-initdb.d/10-stage5-roles.sh' = (Join-Path $PSScriptRoot 'postgres-init-roles.sh')
        '/opt/stage5/probe-pgdata-mount.sh' = (Join-Path $PSScriptRoot 'probe-pgdata-mount.sh')
        '/run/secrets/db_bootstrap_password' = (Get-Stage5SecretPath 'db-bootstrap-password')
        '/run/secrets/db_migration_password' = (Get-Stage5SecretPath 'db-migration-password')
        '/run/secrets/db_password' = (Get-Stage5SecretPath 'db-password')
    }
    $tmpfs = '/var/lib/postgresql/data'
    $seen = @{}
    foreach ($mount in $m.Mounts) {
        $dest = $mount.Destination
        if ($seen.ContainsKey($dest)) { throw 'Duplicate mount.' }
        $seen[$dest] = $true
        if ($dest -ceq $tmpfs -and $mount.Type -ceq 'tmpfs') { continue }
        if (-not $expectedMounts.ContainsKey($dest) -or $mount.Type -cne 'bind' -or
            $mount.RW -ne $false -or
            (Get-Stage5DockerSource $mount.Source) -cne (Get-Stage5FinalPath $expectedMounts[$dest])) {
            throw 'Unexpected mount or bind source.'
        }
    }
    foreach ($dest in $expectedMounts.Keys) {
        if (-not $seen.ContainsKey($dest)) { throw 'Missing expected bind.' }
    }
    if ($null -eq $m.Tmpfs -or @($m.Tmpfs.PSObject.Properties).Count -ne 1 -or
        $m.Tmpfs.PSObject.Properties.Name -cne $tmpfs) { throw 'Unexpected tmpfs configuration.' }
    [pscustomobject]@{
        Scope = 'HOST_METADATA_ONLY'
        Id = $m.Id
        ImageId = $m.ImageId
        StartedAt = $m.StartedAt
        NetworkId = $netId
        Address = $endpoint.IPAddress
    }
    exit 0
} catch {
    [Console]::Error.WriteLine('Stage 5 host metadata check failed. No isolation result is established.')
    exit 1
}
