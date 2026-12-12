from pathlib import Path
p = Path(r"D:\NEXORA\build.ps1")
s = p.read_text(encoding="utf-8-sig")
old = '''& (Join-Path $java "javac.exe") -encoding UTF-8 -source 17 -target 17 -classpath $androidJar -d $classDir $sources
Check-Exit "javac"'''
new = '''$previousJavaPreference = $ErrorActionPreference
$ErrorActionPreference = "Continue"
& (Join-Path $java "javac.exe") -encoding UTF-8 -source 17 -target 17 -classpath $androidJar -d $classDir $sources
$javacExitCode = $LASTEXITCODE
$ErrorActionPreference = $previousJavaPreference
if ($javacExitCode -ne 0) { throw "javac failed with exit code $javacExitCode" }'''
assert old in s
p.write_text(s.replace(old, new, 1), encoding="utf-8")
print("BUILD_SCRIPT_PATCH_OK")
