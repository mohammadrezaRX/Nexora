# NEXORA — Visual Bot Builder

Created by Azrael.

NEXORA is a native Android graph editor and compiler for Rubika bot flows. It creates versioned .nxb packages; it does not poll Rubika, store bot tokens, or execute bot logic.

## Current development slice

- Native Android application (Java, Android SDK).
- Touch canvas for moving/selecting graph nodes and reconnecting output ports to input ports.
- AND/OR condition groups compiled into existing engine condition nodes.
- Block palette: message trigger, send text, condition, temporary variable, conversation memory set/delete and delay.
- Save/open editable .nexproj files; compile/export .nxb packages.
- Local graph validation before export.
- NXB1 binary package writer with SHA-256 integrity digest.
- The central Rubika management bot accepts the exported .nxb file, downloads it through the Rubika file API, validates it and writes it into the selected disabled bot Draft.
- Publishing and activation remain explicit operations in the existing Rubika Bot Builder.

## Build environment

- Android SDK Platform 36
- Android SDK Build Tools 36.0.0 (aapt2, d8, zipalign, apksigner)
- Gradle 9.3.1 wrapper (task runner)
- JDK 17

The project uses the SDK already located under D:\Rubika Bot Builder\android-sdk. The project-specific build selects JDK 17; installed Java distributions are not modified. To avoid relying on Android Studio or resolving the Android Gradle Plugin from the currently unavailable Google Maven endpoint, the build uses the installed SDK tools directly through build.ps1.

## Build

From PowerShell:

    .\gradlew.bat assembleDebug

APK output:

    build\NEXORA-debug.apk

## NXB package

The binary header is big-endian:

| Field | Size |
|---|---:|
| Magic NXB1 | 4 bytes |
| Package schema version | 2 bytes |
| JSON payload length | 4 bytes |
| SHA-256 of payload | 32 bytes |
| UTF-8 JSON payload | variable |

The graph schema mirrors the existing engine's BotDefinition, Node, Edge and allow-listed block registry. Visual layout coordinates are editor metadata and are ignored by the runtime importer.

## Import into the existing engine

The central Rubika bot receives the .nxb attachment and sends it through the same engine package decoder and validator. It creates/uses a Draft for the selected disabled bot and saves through SQLiteGraphRepository. The central bot no longer provides chat-based graph authoring.

    .\.venv\Scripts\python.exe -m scripts.import_nxb --file path\to\MyBot.nxb --bot-id BOT_ID --owner-id OWNER_ID

It does not publish or activate the bot. Never place Rubika bot tokens in an NXB file.

## Boundaries

- No arbitrary Python, shell, JavaScript, or user code in graph packages.
- No direct Android access to the engine SQLite database.
- The central bot preserves registration and management, with a limit of 10 bots per user.
- No change to the existing polling/runtime loop.
- No automatic bot activation.
