<#
.SYNOPSIS
  Verifies the documented repository example (MeetingMemberCommentLikeRepository.cs) in an existing pilot run.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$RunDir,
    [string]$ExampleFile = "MeetingMemberCommentLikeRepository.cs"
)

$ErrorActionPreference = "Stop"
$opsPath = Join-Path $RunDir "extraction\operations.jsonl"
$writersEPath = Join-Path $RunDir "extraction\writers-E.csv"
$writersTPath = Join-Path $RunDir "extraction\writers-T.csv"

foreach ($p in @($opsPath, $writersEPath, $writersTPath)) {
    if (-not (Test-Path $p)) { throw "Required artifact missing: $p" }
}

$matches = @(Get-Content $opsPath | Where-Object { $_ -like "*$ExampleFile*" })
Write-Host "Example file: $ExampleFile"
Write-Host "Matched operation records in operations.jsonl: $($matches.Count)"
$matches | ForEach-Object { Write-Host "  $_" }

Write-Host "`nMatching rows in writers-E.csv:"
Get-Content $writersEPath | Where-Object { $_ -like "*MeetingMemberCommentLike*" } | ForEach-Object { Write-Host "  $_" }

Write-Host "`nMatching rows in writers-T.csv:"
Get-Content $writersTPath | Where-Object { $_ -like "*MeetingMemberCommentLike*" } | ForEach-Object { Write-Host "  $_" }
