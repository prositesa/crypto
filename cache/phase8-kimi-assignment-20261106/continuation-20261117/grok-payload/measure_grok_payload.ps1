param([ValidateSet("Selfcheck","Measure","Materialize")][string]$Mode = "Selfcheck")
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$source = Join-Path $PSScriptRoot "Measure-GrokPayload.cs"
try {
    Add-Type -LiteralPath $source -ErrorAction Stop
    if ($Mode -eq "Materialize") { $result = [GrokPayloadMeasurement]::Materialize() }
    elseif ($Mode -eq "Measure") { $result = [GrokPayloadMeasurement]::Measure() }
    else { $result = [GrokPayloadMeasurement]::Selfcheck() }
    [Console]::WriteLine($result)
    exit 0
} catch {
    # Never print exception text, paths, data, or a stack.
    [Console]::WriteLine('{"status":"REFUSED","reason":"HOST_DATA_HELPER_FAILURE","product_executed":false}')
    exit 1
}
