param(
    [Parameter(Mandatory = $true)]
    [ValidatePattern('^\d+\.\d+\.0$')]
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

$notesPath = Join-Path $root "RELEASE.md"
$releaseText = Get-Content $notesPath -Raw
$marker = "`n# Sana-Chan Version "
$markerIndex = $releaseText.IndexOf($marker)
if ($markerIndex -ge 0) {
    $notes = $releaseText.Substring(0, $markerIndex).Trim()
} else {
    $notes = $releaseText.Trim()
}
if (-not $notes) {
    $notes = "Sana-Chan Version $Version official release."
}

Run-Step "Compile dashboard and bot" {
    py -3.12 tools\sync_server_mirror.py
    if ($LASTEXITCODE -ne 0) { throw "Could not update server/" }
    py -3.12 -m compileall -q -l .
    if ($LASTEXITCODE -ne 0) { throw "Python compile failed" }
}

Run-Step "Run backend release readiness" {
    py -3.12 scripts\release_readiness.py
}

Run-Step "Run release smoke tests" {
    py -3.12 scripts\pre_release_smoke.py
}

if (-not $SkipBuild) {
    Run-Step "Build installers" {
        & "$root\tools\build_installers.ps1" -Version $Version
    }
}

if (-not $SkipCommit) {
    if (-not $CommitMessage) {
        $CommitMessage = "Release official $Version"
    }
    Run-Step "Commit changes" {
        # Every tracked file that changed, including the rebuilt downloads in
        # dist/ (config.json is not tracked), plus the module list, every
        # module and its server/ copy in case one is new.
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
        # Keep the archive in the release commit itself.
        git add -- dist/Sana-Chan-App-Source.zip
        git commit --amend --no-edit
        if ($LASTEXITCODE -ne 0) { throw "Could not add the app source archive to the release commit" }
    }
}

$commit = (git rev-parse HEAD).Trim()


Run-Step "Tag $tag, latest-experimental, and latest-official" {
    git tag $tag $commit
    git tag -f latest-experimental $commit
    git tag -f latest-official $commit
}

Run-Step "Push branch and tags" {
    git push origin main
    git push origin $tag
    git push origin latest-experimental --force
    git push origin latest-official --force
}

Run-Step "Create official version release" {
    gh release create $tag $releaseAssets --repo $Repo --title "Version $Version Official" --notes $notes
}

Run-Step "Update latest-experimental release" {
    gh release edit latest-experimental --repo $Repo --title "Latest Experimental ($Version)" --notes $notes --prerelease
    gh release upload latest-experimental $releaseAssets --repo $Repo --clobber
}

Run-Step "Update latest-official release" {
    gh release edit latest-official --repo $Repo --title "Latest Official ($Version)" --notes $notes --latest
    gh release upload latest-official $releaseAssets --repo $Repo --clobber
}

Run-Step "Verify releases" {
    gh release view $tag --repo $Repo --json tagName,name,isPrerelease,targetCommitish,assets,url
    gh release view latest-experimental --repo $Repo --json tagName,name,isPrerelease,targetCommitish,assets,url
    gh release view latest-official --repo $Repo --json tagName,name,isPrerelease,targetCommitish,assets,url
}
