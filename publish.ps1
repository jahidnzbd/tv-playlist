# publish.ps1 - create the GitHub repo, push, and print the raw playlist links.
#
# First time only:
#     gh auth login          # GitHub.com -> HTTPS -> Yes -> Login with a web browser
# Then:
#     .\publish.ps1
#     .\publish.ps1 -Repo my-iptv -Visibility public
#
# It only ever touches `-Repo`; nothing else on your account is modified.

param(
    [string]$Repo = "tv-playlist",
    [ValidateSet("public", "private")]
    [string]$Visibility = "public",
    [string]$GitHubUser = ""
)

$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

function Fail([string]$Message) {
    Write-Host ""
    Write-Host $Message -ForegroundColor Yellow
    Write-Host ""
    exit 1
}

# 1. authenticated?
gh auth status *> $null
if ($LASTEXITCODE -ne 0) {
    Fail "Not logged in to GitHub. Run this once, then start me again:`n`n    gh auth login`n`n  Choose: GitHub.com -> HTTPS -> Yes (authenticate Git) -> Login with a web browser`n  Then:   .\publish.ps1"
}

# 2. who are we
if (-not $GitHubUser) {
    $GitHubUser = (gh api user --jq .login).Trim()
}
if (-not $GitHubUser) { Fail "Could not read your GitHub username. Try: gh auth status" }
Write-Host "GitHub user : $GitHubUser"
Write-Host "Repo        : $Repo ($Visibility)"

# commit identity, so the commits are attributed to you
if (-not (git config user.name)) { git config user.name $GitHubUser }
if (-not (git config user.email)) {
    $id = (gh api user --jq .id).Trim()
    git config user.email "$id+$GitHubUser@users.noreply.github.com"
}

# 3. clean tree
if (git status --porcelain) {
    git add -A
    git commit -m "chore: update playlist data" | Out-Null
}

# 4. create + push
# gh writes "could not resolve" to stderr, which -ErrorAction Stop would turn into a crash
$ErrorActionPreference = "Continue"
gh repo view "$GitHubUser/$Repo" *> $null
$exists = ($LASTEXITCODE -eq 0)
$ErrorActionPreference = "Stop"

if ($exists) {
    Write-Host "Repository exists - pushing to it..."
    if (git remote get-url origin 2>$null) {
        git remote set-url origin "https://github.com/$GitHubUser/$Repo.git"
    } else {
        git remote add origin "https://github.com/$GitHubUser/$Repo.git"
    }
    git push -u origin main
} else {
    gh repo create $Repo "--$Visibility" --source . --remote origin --push `
        --description "Grouped live-TV playlist (Sports/Bangla/Hindi/English/News/Movies/Kids) with automatic dead-link cleanup"
}

if ($LASTEXITCODE -ne 0) { Fail "Push failed - read the gh/git error above." }

# 5. the links
$branch = (git rev-parse --abbrev-ref HEAD).Trim()
$base = "https://raw.githubusercontent.com/$GitHubUser/$Repo/$branch/iptv"

Write-Host ""
Write-Host "===========================================================" -ForegroundColor Green
Write-Host " RAW LINKS - paste into VLC / TiviMate / OTT Navigator" -ForegroundColor Green
Write-Host "===========================================================" -ForegroundColor Green
Write-Host ""
Write-Host "  Everything, already grouped:" -ForegroundColor Cyan
Write-Host "    $base/all.m3u"
Write-Host ""
Write-Host "  One file per group:" -ForegroundColor Cyan
Get-ChildItem -Path (Join-Path $PSScriptRoot "iptv") -Filter "*.m3u" |
    Where-Object { $_.BaseName -ne "all" } |
    Sort-Object BaseName |
    ForEach-Object { Write-Host ("    {0,-12} {1}/{2}.m3u" -f $_.BaseName, $base, $_.BaseName) }
Write-Host ""
Write-Host "  Repo: https://github.com/$GitHubUser/$Repo" -ForegroundColor DarkGray
Write-Host ""
