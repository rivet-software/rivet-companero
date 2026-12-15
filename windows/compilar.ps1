# Compila la app de Windows en compilado\rivet-companero.exe con el compilador que ya trae Windows.
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
New-Item -ItemType Directory -Force compilado | Out-Null
$csc = Join-Path $env:WINDIR "Microsoft.NET\Framework64\v4.0.30319\csc.exe"
& $csc /nologo /target:winexe /optimize+ /codepage:65001 /win32icon:windows\rivet.ico /out:compilado\rivet-companero.exe `
  /r:System.Web.Extensions.dll /r:System.Windows.Forms.dll /r:System.Drawing.dll /r:Microsoft.VisualBasic.dll /resource:idiomas\companero.json,companero.json windows\Companero.cs windows\Recuperar.cs windows\Idioma.cs
if ($LASTEXITCODE -ne 0) { throw "no compiló" }
Write-Host "listo: compilado\rivet-companero.exe"
