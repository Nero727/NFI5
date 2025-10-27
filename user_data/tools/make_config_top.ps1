# Create a config copy that uses a StaticPairList built from a pairs JSON file.
param(
  [Parameter(Mandatory=$true)][string]$PairsJson,
  [string]$InConfig = "config.json",
  [string]$OutConfig = "config_top60.json"
)

$ErrorActionPreference = 'Stop'

if (-not (Test-Path $PairsJson)) { throw "Pairs JSON not found: $PairsJson" }
if (-not (Test-Path $InConfig)) { throw "Input config not found: $InConfig" }

$pairs = Get-Content -Raw $PairsJson | ConvertFrom-Json
if (-not ($pairs -is [System.Array])) { throw "Pairs JSON must be an array of pair strings." }

$cfg = Get-Content -Raw $InConfig | ConvertFrom-Json

# Build StaticPairList
$static = @{ method = "StaticPairList"; pair_whitelist = @() }
$static.pair_whitelist = @($pairs)

$cfg.pairlists = @($static)

# Also set exchange.pair_whitelist for good measure (some commands read here)
if (-not ($cfg.exchange.PSObject.Properties.Name -contains 'pair_whitelist')) {
  $cfg.exchange | Add-Member -NotePropertyName pair_whitelist -NotePropertyValue @()
}
$cfg.exchange.pair_whitelist = @($pairs)

$cfg | ConvertTo-Json -Depth 12 | Set-Content $OutConfig -Encoding UTF8
Write-Host "Wrote config with top pairs -> $OutConfig (pairs=$($pairs.Count))"

