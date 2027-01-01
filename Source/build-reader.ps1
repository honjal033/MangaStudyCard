param([string]$OutputPath)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$out = Split-Path -Parent $PSScriptRoot
if (-not $OutputPath) { $OutputPath = Join-Path $out 'MangaStudyCard.exe' }
$nativeSources = @(Get-ChildItem -LiteralPath (Join-Path $PSScriptRoot 'app/native') -Filter '*.cs' | ForEach-Object { $_.FullName })
& "$env:WINDIR/Microsoft.NET/Framework64/v4.0.30319/csc.exe" /nologo /target:winexe /win32icon:app/native/MangaStudyCard.ico /win32manifest:app/native/reader.manifest /codepage:65001 /platform:x64 "/out:$OutputPath" /r:System.Windows.Forms.dll /r:System.Drawing.dll /r:System.Web.Extensions.dll "/r:$out/Microsoft.Web.WebView2.Core.dll" "/r:$out/Microsoft.Web.WebView2.WinForms.dll" @nativeSources
exit $LASTEXITCODE
