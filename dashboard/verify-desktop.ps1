param(
    [Parameter(Mandatory)][string]$AdomdPath,
    [Parameter(Mandatory)][int]$Port
)
$ErrorActionPreference = 'Stop'
$summary = Join-Path (Split-Path $PSScriptRoot) 'data/summary'
$null = [Reflection.Assembly]::LoadFrom($AdomdPath)
$conn = [Microsoft.AnalysisServices.AdomdClient.AdomdConnection]::new("Data Source=localhost:${Port};")
$command = $null
$reader = $null
try {
    $conn.Open()
    $catalog = $conn.GetSchemaDataSet('DBSCHEMA_CATALOGS', $null)
    if ($catalog.Tables[0].Rows.Count -ne 1) {
        throw 'Expected one Analysis Services catalog for the selected Desktop instance.'
    }
    $conn.ChangeDatabase([string]$catalog.Tables[0].Rows[0]['CATALOG_NAME'])
    $command = $conn.CreateCommand()
    $command.CommandText = @'
EVALUATE
ROW(
  "accounts", [Account count],
  "defaults", [Default count],
  "default_rate", [Observed default rate],
  "exposure_ntd_m", [Credit limits (NT$m)],
  "holdout", [Held-out accounts],
  "holdout_default_rate", [Holdout default rate],
  "holdout_pd", [Holdout PD],
  "loss_ntd_m", [Modeled loss proxy (NT$m)],
  "approval_20", [Approval rate],
  "approval_default_20", [Approved default rate],
  "approval_loss_20_ntd_m", [Approved loss proxy (NT$m)],
  "approval_25", CALCULATE([Approval rate], Cutoff[cutoff] = 0.25),
  "approval_default_25", CALCULATE([Approved default rate], Cutoff[cutoff] = 0.25),
  "approval_loss_25_ntd_m", CALCULATE([Approved loss proxy (NT$m)], Cutoff[cutoff] = 0.25),
  "severe_accounts", CALCULATE([Account count], Repayment[repayment_band] = "2+ months late"),
  "severe_defaults", CALCULATE([Default count], Repayment[repayment_band] = "2+ months late"),
  "severe_rate", CALCULATE([Observed default rate], Repayment[repayment_band] = "2+ months late")
)
'@
    $reader = $command.ExecuteReader()
    if (-not $reader.Read()) { throw 'Desktop DAX query returned no results.' }
    $actual = [ordered]@{}
    for ($idx = 0; $idx -lt $reader.FieldCount; $idx++) {
        if ($reader.IsDBNull($idx)) { throw "DAX returned a blank in column $idx" }
        $actual[$reader.GetName($idx).Trim('[', ']')] = $reader.GetValue($idx)
    }
    $portfolio = Import-Csv -LiteralPath (Join-Path $summary 'portfolio.csv')
    $severe = $portfolio | Where-Object repayment_band -eq '2+ months late'
    $risk = Import-Csv -LiteralPath (Join-Path $summary 'risk.csv')
    $all = Import-Csv -LiteralPath (Join-Path $summary 'cutoffs.csv') | Where-Object repayment_band -eq All
    $policy20 = $all | Where-Object { [double]$_.cutoff -eq 0.20 }
    $policy25 = $all | Where-Object { [double]$_.cutoff -eq 0.25 }
    $accounts = ($portfolio | Measure-Object accounts -Sum).Sum
    $defaults = ($portfolio | Measure-Object defaults -Sum).Sum
    $holdout = ($risk | Measure-Object accounts -Sum).Sum
    $severeAccounts = ($severe | Measure-Object accounts -Sum).Sum
    $severeDefaults = ($severe | Measure-Object defaults -Sum).Sum
    $expected = @{
        accounts = $accounts
        defaults = $defaults
        default_rate = $defaults / $accounts
        exposure_ntd_m = ($portfolio | Measure-Object credit_limit_ntd -Sum).Sum / 1000000
        holdout = $holdout
        holdout_default_rate = ($risk | Measure-Object defaults -Sum).Sum / $holdout
        holdout_pd = ($risk | Measure-Object pd_sum -Sum).Sum / $holdout
        loss_ntd_m = ($risk | Measure-Object expected_loss_ntd -Sum).Sum / 1000000
        approval_20 = [double]$policy20.approval_rate
        approval_default_20 = [double]$policy20.approved_event_rate
        approval_loss_20_ntd_m = [double]$policy20.approved_expected_loss / 1000000
        approval_25 = [double]$policy25.approval_rate
        approval_default_25 = [double]$policy25.approved_event_rate
        approval_loss_25_ntd_m = [double]$policy25.approved_expected_loss / 1000000
        severe_accounts = $severeAccounts
        severe_defaults = $severeDefaults
        severe_rate = $severeDefaults / $severeAccounts
    }
    foreach ($key in $expected.Keys) {
        if (-not $actual.Contains($key) -or [Math]::Abs($actual[$key] - $expected[$key]) -gt 0.000001) {
            throw "DAX mismatch at $key"
        }
    }
    $result = @{engine='Power BI Desktop local Analysis Services'; status='passed'; checks=$actual}
    [IO.File]::WriteAllText((Join-Path $summary 'desktop-evidence.json'),
        ($result | ConvertTo-Json -Depth 4) + [Environment]::NewLine)
    Write-Output "Reconciled $($expected.Count) Desktop DAX values against Python."
}
finally {
    if ($reader) { $reader.Dispose() }
    if ($command) { $command.Dispose() }
    $conn.Dispose()
}
