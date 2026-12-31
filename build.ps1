$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not [string]::IsNullOrWhiteSpace($env:ANDROID_SDK_ROOT)) {
    $sdk = $env:ANDROID_SDK_ROOT
} elseif (-not [string]::IsNullOrWhiteSpace($env:ANDROID_HOME)) {
    $sdk = $env:ANDROID_HOME
} else {
    $sdk = "D:\Rubika Bot Builder\android-sdk"
}
$javaHome = if (-not [string]::IsNullOrWhiteSpace($env:JAVA_HOME)) {
    $env:JAVA_HOME
} else {
    "C:\Program Files\Java\jdk-17"
}
$bt = Join-Path $sdk "build-tools\36.0.0"
$androidJar = Join-Path $sdk "platforms\android-36\android.jar"
$java = Join-Path $javaHome "bin"
$build = Join-Path $root "build"
$resZip = Join-Path $build "compiled-resources.zip"
$unsigned = Join-Path $build "app-unsigned.apk"
$aligned = Join-Path $build "app-aligned.apk"
$dexDir = Join-Path $build "dex"
$classDir = Join-Path $build "classes"
$keystore = Join-Path $build "nexora-debug.keystore"
$apk = Join-Path $build "NEXORA-debug.apk"

function Check-Exit($step) {
    if ($LASTEXITCODE -ne 0) { throw "$step failed with exit code $LASTEXITCODE" }
}

if (!(Test-Path $androidJar)) { throw "Android platform jar not found: $androidJar" }
foreach ($tool in @("aapt2.exe", "d8.bat", "zipalign.exe", "apksigner.bat")) {
    if (!(Test-Path (Join-Path $bt $tool))) { throw "Missing Android build tool: $tool" }
}
if (!(Test-Path (Join-Path $java "javac.exe"))) { throw "JDK 17 javac not found." }

$oldJavaOptions = $env:_JAVA_OPTIONS
$env:_JAVA_OPTIONS = ""
$env:JAVA_HOME = $javaHome
$env:PATH = "$java;$env:PATH"

New-Item -ItemType Directory -Force -Path $build, $dexDir, $classDir | Out-Null
Remove-Item $resZip, $unsigned, $aligned, $apk -Force -ErrorAction SilentlyContinue
Remove-Item $dexDir, $classDir -Recurse -Force -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force -Path $dexDir, $classDir | Out-Null

Write-Host "[1/6] Compile Android resources..."
& (Join-Path $bt "aapt2.exe") compile --dir (Join-Path $root "app\src\main\res") -o $resZip
Check-Exit "aapt2 compile"

Write-Host "[2/6] Link manifest and resources..."
$assetsDir = Join-Path $root "app\src\main\assets"
$linkArgs = @("link", "-o", $unsigned, "-I", $androidJar, "--manifest", (Join-Path $root "app\src\main\AndroidManifest.xml"), "--java", (Join-Path $build "generated"), "--min-sdk-version", "23", "--target-sdk-version", "36", "--version-code", "1", "--version-name", "0.1.0", "--auto-add-overlay", $resZip)
& (Join-Path $bt "aapt2.exe") @linkArgs
Check-Exit "aapt2 link"
if (Test-Path $assetsDir) {
    & (Join-Path $java "jar.exe") uf $unsigned -C (Join-Path $root "app\src\main") assets
    Check-Exit "Asset packaging"
}

Write-Host "[3/6] Compile Java sources..."
$sourceRoots = @(
    (Join-Path $root "app\src\main\java"),
    (Join-Path $build "generated")
)
$sources = @()
foreach ($sourceRoot in $sourceRoots) {
    if (Test-Path $sourceRoot) {
        $sources += @(Get-ChildItem $sourceRoot -Filter "*.java" -Recurse |
            ForEach-Object { $_.FullName })
    }
}
if ($sources.Count -eq 0) { throw "No Java source files found." }
$previousJavaPreference = $ErrorActionPreference
$ErrorActionPreference = "Continue"
& (Join-Path $java "javac.exe") -encoding UTF-8 -source 17 -target 17 -classpath $androidJar -d $classDir $sources
$javacExitCode = $LASTEXITCODE
$ErrorActionPreference = $previousJavaPreference
if ($javacExitCode -ne 0) { throw "javac failed with exit code $javacExitCode" }

Write-Host "[4/6] Convert classes to DEX..."
$classFiles = @(Get-ChildItem $classDir -Filter "*.class" -Recurse | ForEach-Object { $_.FullName })
& (Join-Path $bt "d8.bat") --lib $androidJar --min-api 23 --output $dexDir $classFiles
Check-Exit "d8"

Write-Host "[5/6] Package, align and sign..."
& (Join-Path $java "jar.exe") uf $unsigned -C $dexDir classes.dex
Check-Exit "APK dex packaging"
& (Join-Path $bt "zipalign.exe") -f 4 $unsigned $aligned
Check-Exit "zipalign"

if (!(Test-Path $keystore)) {
    & (Join-Path $java "keytool.exe") -genkeypair -noprompt -keystore $keystore -alias nexora-debug -storepass android -keypass android -dname "CN=NEXORA Debug,O=Azrael,C=IR" -keyalg RSA -keysize 2048 -validity 10000
    Check-Exit "debug keystore generation"
}

& (Join-Path $bt "apksigner.bat") sign --ks $keystore --ks-key-alias nexora-debug --ks-pass pass:android --key-pass pass:android --out $apk $aligned
Check-Exit "apksigner sign"
Write-Host "[6/6] Verify APK..."
& (Join-Path $bt "apksigner.bat") verify --verbose $apk
Check-Exit "apksigner verify"

if ($oldJavaOptions) { $env:_JAVA_OPTIONS = $oldJavaOptions } else { Remove-Item Env:_JAVA_OPTIONS -ErrorAction SilentlyContinue }
Write-Host "BUILD SUCCESS: $apk"
Get-Item $apk | Select-Object FullName, Length, LastWriteTime
