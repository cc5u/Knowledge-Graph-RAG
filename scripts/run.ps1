# Runs Python with PYTHONUTF8=1 forced, then forwards all args to it.
# Needed because docling's Granite-Docling pipeline (via torch.compile) reads a file
# without an explicit encoding; Python then falls back to the OS codepage, which is not
# UTF-8 on this machine and corrupts on non-ASCII bytes it hits during ingest.
$env:PYTHONUTF8 = "1"

$repoRoot = Split-Path -Parent $PSScriptRoot

if (Get-Command uv -ErrorAction SilentlyContinue) {
    uv run --project $repoRoot python @args
} else {
    & "$repoRoot\.venv\Scripts\python.exe" @args
}
