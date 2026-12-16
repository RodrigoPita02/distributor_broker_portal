<#
.SYNOPSIS
  Stops and removes the Distributor & Broker Portal Windows service (NSSM).

.EXAMPLE
  .\uninstall-service.ps1
#>
[CmdletBinding()]
param(
    [string]$NssmPath = "nssm",
    [string]$ServiceName = "DistributorBrokerPortal"
)

$ErrorActionPreference = "Stop"

$current = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = New-Object Security.Principal.WindowsPrincipal($current)
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw "Run this script from an elevated PowerShell (Administrator)."
}

$nssmCmd = Get-Command $NssmPath -ErrorAction SilentlyContinue
if (-not $nssmCmd) {
    throw "NSSM not found ('$NssmPath'). Pass -NssmPath if needed."
}
$nssm = $nssmCmd.Source

$existing = Get-Service -Name $ServiceName -ErrorAction SilentlyContinue
if (-not $existing) {
    Write-Host "Service '$ServiceName' is not installed."
    exit 0
}

Write-Host "Stopping and removing '$ServiceName'..."
& $nssm stop $ServiceName confirm
& $nssm remove $ServiceName confirm
Write-Host "Done."
