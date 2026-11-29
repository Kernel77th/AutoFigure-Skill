[CmdletBinding()]
param(
    [string]$CodexHome,
    [switch]$Force,
    [string]$SamPython,
    [string]$SamSource,
    [string]$SamCheckpoint
)

$ErrorActionPreference = 'Stop'
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)

$packageRoot = [System.IO.Path]::GetFullPath($PSScriptRoot)
$sourceSkill = Join-Path $packageRoot 'autofigure-sam-image2'
if (-not (Test-Path -LiteralPath (Join-Path $sourceSkill 'SKILL.md') -PathType Leaf)) {
    throw "Package is incomplete: autofigure-sam-image2\SKILL.md was not found."
}

if ([string]::IsNullOrWhiteSpace($CodexHome)) {
    $CodexHome = $env:CODEX_HOME
    if ([string]::IsNullOrWhiteSpace($CodexHome)) {
        $userProfile = [Environment]::GetFolderPath('UserProfile')
        $CodexHome = Join-Path $userProfile '.codex'
    }
}

$resolvedCodexHome = [System.IO.Path]::GetFullPath($CodexHome)
$skillsRoot = Join-Path $resolvedCodexHome 'skills'
$targetSkill = Join-Path $skillsRoot 'autofigure-sam-image2'

$providedSamPaths = @($SamPython, $SamSource, $SamCheckpoint) | Where-Object {
    -not [string]::IsNullOrWhiteSpace($_)
}
if ($providedSamPaths.Count -ne 0 -and $providedSamPaths.Count -ne 3) {
    throw 'Provide -SamPython, -SamSource, and -SamCheckpoint together, or omit all three.'
}

if ($providedSamPaths.Count -eq 3) {
    $resolvedPython = [System.IO.Path]::GetFullPath($SamPython)
    $resolvedSource = [System.IO.Path]::GetFullPath($SamSource)
    $resolvedCheckpoint = [System.IO.Path]::GetFullPath($SamCheckpoint)

    if (-not (Test-Path -LiteralPath $resolvedPython -PathType Leaf)) {
        throw "SAM Python was not found: $resolvedPython"
    }
    if (-not (Test-Path -LiteralPath $resolvedSource -PathType Container)) {
        throw "SAM3 source directory was not found: $resolvedSource"
    }
    if (-not (Test-Path -LiteralPath $resolvedCheckpoint -PathType Leaf)) {
        throw "SAM3 checkpoint was not found: $resolvedCheckpoint"
    }
}

$existingRuntimeJson = $null
if (Test-Path -LiteralPath $targetSkill -PathType Container) {
    if (-not $Force) {
        throw "The Skill already exists at $targetSkill. Rerun with -Force to back it up and update it."
    }

    $existingRuntimePath = Join-Path $targetSkill 'references\local_runtime.json'
    if (Test-Path -LiteralPath $existingRuntimePath -PathType Leaf) {
        $existingRuntimeJson = Get-Content -LiteralPath $existingRuntimePath -Raw -Encoding UTF8
    }

    $backupRoot = Join-Path $resolvedCodexHome 'skill-backups'
    New-Item -ItemType Directory -Path $backupRoot -Force | Out-Null
    $backupStamp = Get-Date -Format 'yyyyMMdd-HHmmss-fffffff'
    $backupPath = Join-Path $backupRoot "autofigure-sam-image2.backup-$backupStamp"
    Copy-Item -LiteralPath $targetSkill -Destination $backupPath -Recurse
    Write-Host "Existing Skill backed up to: $backupPath"
}

New-Item -ItemType Directory -Path $targetSkill -Force | Out-Null
foreach ($entry in Get-ChildItem -LiteralPath $sourceSkill -Force) {
    if ($entry.Name -ne 'references') {
        Copy-Item -LiteralPath $entry.FullName -Destination $targetSkill -Recurse -Force
    }
}
$sourceReferences = Join-Path $sourceSkill 'references'
$targetReferences = Join-Path $targetSkill 'references'
New-Item -ItemType Directory -Path $targetReferences -Force | Out-Null
Get-ChildItem -LiteralPath $sourceReferences -Force |
    Where-Object Name -ne 'local_runtime.json' |
    Copy-Item -Destination $targetReferences -Recurse -Force

$runtimePath = Join-Path $targetSkill 'references\local_runtime.json'
if ($providedSamPaths.Count -eq 3) {
    $runtimeConfig = [ordered]@{
        python = $resolvedPython
        sam3_source = $resolvedSource
        checkpoint = $resolvedCheckpoint
        checkpoint_repo = 'facebook/sam3'
        checkpoint_bytes = (Get-Item -LiteralPath $resolvedCheckpoint).Length
        checkpoint_sha256 = ''
        sam3_git_commit = ''
        token_persisted = $false
    }
    $runtimeJson = ($runtimeConfig | ConvertTo-Json) + [Environment]::NewLine
    [System.IO.File]::WriteAllText($runtimePath, $runtimeJson, $utf8NoBom)
    Write-Host 'Local SAM3 paths were written to references\local_runtime.json.'
}
elseif ($null -ne $existingRuntimeJson) {
    [System.IO.File]::WriteAllText($runtimePath, $existingRuntimeJson, $utf8NoBom)
    Write-Host 'Preserved the existing local SAM3 runtime configuration.'
}
else {
    Copy-Item -LiteralPath (Join-Path $targetReferences 'local_runtime.example.json') -Destination $runtimePath
    Write-Warning 'SAM3 paths are not configured yet. Follow INSTALL.md or edit references\local_runtime.json.'
}

Write-Host "Installed Skill: $targetSkill"
Write-Host 'Restart Codex or start a new task so the Skill list reloads.'
Write-Host "Runtime check: python `"$targetSkill\scripts\check_local.py`""
