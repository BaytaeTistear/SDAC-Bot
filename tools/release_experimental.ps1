param(
    [Parameter(Mandatory = $true)]
    [ValidatePattern('^\d+\.\d+\.\d+$')]
    [string]$Version,

    [string]$Repo = "BaytaeTistear/SDAC-Bot",
    [string]$CommitMessage = "",
    [switch]$SkipCommit,
    [switch]$SkipBuild
)

$ErrorActionPreference = "Stop"

function Run-Step {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Label,
        [Parameter(Mandatory = $true)]
        [scriptblock]$Script
    )
    Write-Host "==> $Label" -ForegroundColor Cyan
    & $Script
}

# Every Python module Sana runs (see app_modules.txt).
function Get-AppModules {
    Get-Content -LiteralPath (Join-Path $root "app_modules.txt") |
        ForEach-Object { $_.Trim() } |
        Where-Object { $_ -and -not $_.StartsWith("#") }
}

$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $root

$tag = "version-$Version"
$notes = @"
Latest experimental build: Version $Version.

Update with:
- sana-update latest-experimental
- sana-update $Version
"@

Run-Step "Update the server/ copy" {
    py -3.12 tools\sync_server_mirror.py
    if ($LASTEXITCODE -ne 0) { throw "Could not update server/" }
}

Run-Step "Compile dashboard and bot" {
    py -3.12 -m compileall -q -l .
    if ($LASTEXITCODE -ne 0) { throw "Python compile failed" }
}

Run-Step "Run backend release readiness" {
    py -3.12 scripts\release_readiness.py
    if ($LASTEXITCODE -ne 0) { throw "Release readiness failed" }
}

Run-Step "Run release smoke tests" {
    py -3.12 scripts\pre_release_smoke.py
    if ($LASTEXITCODE -ne 0) { throw "Release smoke tests failed" }
}

if (-not $SkipBuild) {
    Run-Step "Build installers" {
        & "$root\tools\build_installers.ps1" -Version $Version
    }
}

if (-not $SkipCommit) {
    if (-not $CommitMessage) {
        $CommitMessage = "Release experimental $Version"
    }
    Run-Step "Commit changes" {
        # Every tracked file that changed, including the rebuilt downloads in
        # dist/ (config.json is not tracked, so a server's own settings are
        # never picked up), plus the module list, every module and its
        # server/ copy in case one is new.
        git add -u
        git add -- app_modules.txt server/app_modules.txt
        git add -- (Get-AppModules)
        git add -- (Get-AppModules | ForEach-Object { "server/$_" })
        git commit -m $CommitMessage
        if ($LASTEXITCODE -ne 0) { throw "Commit failed" }
    }
}

Run-Step "Archive app source" {
    git archive --format=zip --output=dist/Sana-Chan-App-Source.zip HEAD apps/sana-official-app
    if (-not $SkipCommit -and (git status --porcelain -- dist/Sana-Chan-App-Source.zip)) {
        # Keep the archive in the release commit itself, so no separate
        # "align app source archive" commit is needed afterwards.
        git add -- dist/Sana-Chan-App-Source.zip
        git commit --amend --no-edit
        if ($LASTEXITCODE -ne 0) { throw "Could not add the app source archive to the release commit" }
    }
}

$commit = (git rev-parse HEAD).Trim()

$releaseAssets = @(
    "systemd/sana-bot.service.template",
    "systemd/sana-dashboard.service.template",
    "systemd/sana-journald.conf",
    "nginx/sana-dashboard.conf.template",
    "scripts/rollback_ubuntu.sh",
    "scripts/install_journal_limits.sh",
    "scripts/check_production.sh",
    "scripts/install_ubuntu.sh",
    "scripts/install_backup_prereqs.sh",
    "dist/Sana-Chan-Linux-Installer.sh",
    "dist/Sana-Chan-Linux-Installer.sh.sha256",
    "dist/sana-install",
    "dist/Sana-Chan-Ubuntu-Update.sh",
    "dist/Sana-Chan-Windows-Installer.exe",
    "dist/Sana-Chan-Windows-Update.ps1",
    "dist/sana-update",
    "dist/sanachan-update",
    "dist/Sana-Chan-Android-Debug.apk",
    "dist/Sana-Chan-Android-Debug.apk.sha256",
    "dist/Sana-Chan-Android-Release.aab",
    "dist/Sana-Chan-Android-Release.aab.sha256",
    "dist/Sana-Chan-App-Source.zip"
)

Run-Step "Tag $tag and latest-experimental" {
    git tag $tag $commit
    git tag -f latest-experimental $commit
}

Run-Step "Push branch and tags" {
    git push origin main
    git push origin $tag
    git push origin latest-experimental --force
}

Run-Step "Create version release" {
    gh release create $tag @releaseAssets --repo $Repo --title "Version $Version Experimental" --notes $notes --prerelease
}

Run-Step "Update latest-experimental release" {
    gh release edit latest-experimental --repo $Repo --title "Latest Experimental ($Version)" --notes $notes --prerelease
    gh release upload latest-experimental @releaseAssets --repo $Repo --clobber
}

Run-Step "Verify releases" {
    gh release view $tag --repo $Repo --json tagName,name,isPrerelease,targetCommitish,assets,url
    gh release view latest-experimental --repo $Repo --json tagName,name,isPrerelease,targetCommitish,assets,url
}
