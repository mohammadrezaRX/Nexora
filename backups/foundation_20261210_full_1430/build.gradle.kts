plugins {
    base
}

tasks.register<Exec>("assembleDebug") {
    group = "build"
    description = "Build the Android APK directly with the installed Android SDK tools."
    workingDir = projectDir
    commandLine("powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
        "-File", file("build.ps1").absolutePath)
}

tasks.named("build") {
    dependsOn("assembleDebug")
}
