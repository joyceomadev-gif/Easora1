param(
    [string]$Tags = "/om_account_budget,/om_account_asset,/om_account_reconcile,/om_dynamic_reports",
    [string]$Modules = "",
    [string]$TemplateDb = "easorar_template_base",
    [string]$MemoryLimit = "1536m",
    [string]$DbContainer = "saas-master-db",
    [string]$Network = "saas_control_net",
    [string]$Image = "odoo-tenant:19.0"
)

$ErrorActionPreference = "Stop"
$TestDb = "ci_test_" + [guid]::NewGuid().ToString("N").Substring(0, 8)
$ContainerName = "ci-runner-$TestDb"

Write-Host "=== ZGIL Odoo 19 CI Test Runner ===" -ForegroundColor Cyan
Write-Host "Template DB : $TemplateDb"
Write-Host "Test DB     : $TestDb"
Write-Host "Tags        : $Tags"
if ($Modules) { Write-Host "Install Mods: $Modules" }

try {
    docker exec $DbContainer psql -U postgres -c "DROP DATABASE IF EXISTS $TestDb;" | Out-Null
    docker exec $DbContainer psql -U postgres -c "CREATE DATABASE $TestDb TEMPLATE $TemplateDb OWNER odoo;" | Out-Null

    $OdooArgs = @(
        "odoo",
        "--db_host=db",
        "--db_port=5432",
        "--db_user=odoo",
        "-d", $TestDb,
        "--test-enable",
        "--test-tags", $Tags,
        "--limit-memory-soft=0",
        "--limit-memory-hard=0",
        "--stop-after-init",
        "--logfile="
    )
    if ($Modules) {
        $OdooArgs += @("-i", $Modules)
    }

    $DockerArgs = @(
        "run", "--rm",
        "--name", $ContainerName,
        "--network", $Network,
        "--memory", $MemoryLimit,
        "--memory-swap", $MemoryLimit,
        "-e", "HOST=db",
        "-e", "PORT=5432",
        "-e", "USER=odoo",
        "-e", "PASSWORD=odoo",
        "-e", "PGHOST=db",
        "-e", "PGPORT=5432",
        "-e", "PGUSER=odoo",
        "-e", "PGPASSWORD=odoo",
        $Image
    ) + $OdooArgs

    & docker @DockerArgs
    $ExitCode = $LASTEXITCODE
    if ($ExitCode -ne 0) {
        Write-Host "CI tests failed with exit code $ExitCode" -ForegroundColor Red
        exit $ExitCode
    }
    Write-Host "CI tests passed!" -ForegroundColor Green
}
finally {
    docker exec $DbContainer psql -U postgres -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '$TestDb' AND pid <> pg_backend_pid();" 2>$null | Out-Null
    docker exec $DbContainer psql -U postgres -c "DROP DATABASE IF EXISTS $TestDb;" 2>$null | Out-Null
}
