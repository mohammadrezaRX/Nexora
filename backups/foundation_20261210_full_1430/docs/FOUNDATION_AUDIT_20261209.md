# NEXORA Foundation Audit & Architecture Plan
Date: 2026-12-09
Scope: Read-only audit of the Android editor and Rubika Bot Builder engine. No source files were changed.

## 1. Product constraints confirmed
- NEXORA is a professional visual bot-building environment for creators who may distribute or sell their bots.
- Bot creators work only through visual blocks, forms, settings, and graph connections. They do not write arbitrary code.
- The Rubika Bot Builder remains the trusted runtime, token vault, polling coordinator, and message sender.
- NXB import creates a draft only; publish and activation remain explicit.
- No arbitrary Python, JavaScript, shell, imports, or executable user payloads are allowed in projects.

## 2. Current implementation observed

### Android editor (D:\NEXORA)
- Native Android Java application.
- GraphDocument.java: 776 lines. Owns node/edge collections, graph mutations, branch insertion, deletion/reconnection, snapshots/rollback, project parsing, and JSON serialization. Node also contains visual x/y coordinates.
- GraphValidator.java: 318 lines. Contains a hard-coded block-kind allow-list, per-kind config checks, and hard-coded output-port rules.
- GraphCanvasView.java: 887 lines. Combines drawing, visual block labels/details/ports, hit testing, touch handling, node dragging, panning, zoom, and connection gestures.
- MainActivity.java: 2,270 lines. Combines screen composition, editor state, block palette, forms/dialogs, variable pickers, project file I/O, and export/import flows.
- NxbCompiler.java: 33 lines. Validates and writes the NXB1 header, payload length, SHA-256 digest, and JSON payload.
- data.record has editor integration and is recognized by the Android graph validator and canvas.
- app/src/test contains no test source files.

### Runtime (D:\Rubika Bot Builder)
- Engine models are immutable dataclasses (Node, Edge, BotDefinition, ExecutionStep).
- BlockRegistry/BlockSpec is an allow-list with required config keys and output ports.
- Detailed config validation is separately hard-coded in validation.py.
- BotEngine executes block kinds through a large kind-based dispatch in runtime.py.
- Runtime variables are currently held in ExecutionContext.variables (a dictionary). Conversation-persistent values are stored separately and scoped by bot/chat.
- Generic record storage is implemented in record_store.py and scoped by bot, chat, collection, and record ID.
- NXB decoder validates the package header, digest, package schema, engine contract, graph, and then imports to a disabled bot draft.

## 3. Verified checks
- Python engine/controller suite: 110 tests passed, 0 failed (unittest discovery, 2026-12-09).
- This is automated local testing, not live Rubika acceptance testing.
- No Android Java test files were present under app/src/test.
- The project root has no Git repository metadata, so git status/diff is unavailable. Existing dated backups are present and should be preserved.
- No source files were modified during this audit.

## 4. Important compatibility defect
GraphDocument.serializeJson() writes engineContractVersion = 5, but GraphDocument.fromProjectJson() currently accepts only versions 2, 3, and 4. MainActivity uses fromProjectJson() when opening a .nexproj file and when restoring saved graph state. Therefore, a project saved by the current editor as contract 5 can be rejected when reopened/restored. This is a confirmed source-level mismatch and should be the first compatibility repair, with a regression test.

The NXB runtime importer already declares support for engine contract versions 2, 3, 4, and 5. NEXORA docs/ARCHITECTURE.md and docs/STATUS.md still describe contract 4, while FOUNDATION_ROADMAP.md describes contract 5; documentation is inconsistent.

## 5. Main architectural problems
1. Block contracts are duplicated across Android GraphValidator, GraphCanvasView, GraphDocument, Python BlockRegistry, Python validation, and Python runtime dispatch. Adding a block requires coordinated edits in many locations.
2. BlockSpec currently describes required config keys and output names, but not a complete field/type/default/constraint/UI/port/version contract.
3. Android graph data and editor layout are mixed: Node includes x/y, and GraphDocument combines graph domain operations with serialization and editor-oriented behavior.
4. MainActivity and GraphCanvasView have too many responsibilities, making future editor changes risky.
5. The variable system has runtime values and persistence scopes, but no first-class typed variable definitions, explicit scope model, or unified reference validation.
6. Validation exists on both sides but is independently implemented; mismatched rules can allow a project in the editor that the runtime rejects, or vice versa.
7. Project format version, package schema version, and engine contract version exist but need explicit, separate compatibility/migration policies.

## 6. Target architecture (design, not yet implementation)

### A. Shared Block Catalog / Schema
Create one canonical, non-executable block catalog expressed as structured data. It defines:
- stable block kind and block schema version;
- category, Persian display name, description, and visual metadata;
- configuration fields, types, defaults, required/optional status, and bounded constraints;
- execution ports and, when introduced, typed data ports;
- compatibility/deprecation metadata and required engine contract.

The Android editor consumes the catalog to render standard forms, labels, categories, and ports. The engine consumes the same contract to build its allow-list and validate structure/configuration. Build-time packaging should deliver the same catalog to both applications; neither runtime should depend on an arbitrary external path.

The catalog is descriptive data, not executable code. It must not allow creators to upload scripts or define arbitrary runtime handlers. Actual block behavior remains implemented by trusted, shipped engine handlers.

### B. Graph Domain
Separate a platform-independent graph model (nodes, edges, IDs, configuration, graph metadata) from editor-only layout (positions, zoom, viewport, selection). Keep graph mutations behind explicit operations/commands instead of exposing mutable collections to every UI class.

### C. Editor Application Layer
Split MainActivity responsibilities incrementally into screen composition, editor controller/state, block palette, property-form rendering, project repository, and export/import coordination. Keep GraphCanvasView focused on rendering and translating gestures into editor intents; move graph mutation decisions into the editor layer.

### D. Variable & Type System
Define built-in immutable system variables, creator variables, and explicit scopes:
- execution scope (one message execution);
- conversation scope (persistent per bot/chat with TTL);
- bot settings scope (creator-configured values, with secrets stored only in the credential vault).

Define supported value types and conversion/null/missing-value behavior before changing runtime semantics. Variable references in templates and conditions must resolve consistently in editor validation and runtime. Preserve current variable behavior through migration adapters.

### E. Engine Registry, Validation, and Runtime
Use the shared catalog for block identity, config shape, output ports, and basic constraints. Keep specialized semantic validation where a block genuinely needs it, but do not duplicate the catalog's structural rules. Move runtime behavior behind a trusted handler registry keyed by allow-listed block kind. No user-authored code execution.

### F. Compiler and Versioning
Keep editor project files (.nexproj) distinct from executable NXB packages. Project files include layout and editor metadata; NXB contains only validated executable graph data. Version project format, package schema, engine contract, and individual block schema separately. Add explicit migrations and compatibility tests for existing contract versions 2-5.

## 7. Recommended migration sequence
0. Repair and test the current contract-5 project open/restore mismatch.
1. Write compatibility fixtures for existing .nexproj and .nxb versions; document current block catalog and output ports.
2. Introduce the shared descriptive block catalog without changing runtime behavior.
3. Make Android GraphValidator, canvas labels/ports, and editor forms consume catalog metadata incrementally.
4. Make Python registry and structural validation consume the same catalog; preserve specialized semantic validators.
5. Separate graph domain from layout and centralize graph editing commands.
6. Split MainActivity and canvas responsibilities without changing UX.
7. Introduce explicit variable metadata, types, and scopes with backward-compatible conversion.
8. Move runtime dispatch to trusted registered handlers.
9. Add end-to-end compatibility and regression coverage, then revise architecture/status docs.

## 8. Non-goals for this foundation
- No arbitrary user code, scripting editor, or plugin code execution.
- No automatic bot activation.
- No wholesale rewrite of the editor or runtime.
- No redesign of the visual theme as part of the core architecture work.
- No LAN bridge or direct Android access to the engine database.

## 9. Immediate next implementation slice
Fix contract-5 project loading/restoration first and add regression coverage. Then introduce the shared block catalog as descriptive data, beginning with a parity check between the Android allow-list/output ports and Python BlockRegistry. Preserve the current 110 passing Python tests throughout the migration.


## اصلاح تصمیم‌های محصول — 2026-12-10

این بخش تصمیم‌های قبلی داخل این گزارش را در موارد تعارض، صریحاً جایگزین می‌کند:

- هیچ Work Item System، Conversation Routing یا Activity/History subsystem جداگانه‌ای ساخته نمی‌شود.
- تیکت/مورد کاری همان گفت‌وگو است؛ شناسهٔ همان گفتگو برای ارجاع به آن کفایت می‌کند.
- سیستم چند اکانت ادمین و مجوزهای متفاوت فعلاً پیاده‌سازی نمی‌شود و به آینده موکول است.
- `data.record` محور بنیادسازی نیست و نباید در هسته یا تجربهٔ اصلی سازنده باقی بماند.
- Dropdownهای مبتنی بر Android Spinner باید با کنترل‌های بازشوی گرافیکی خود Nexora جایگزین شوند.

برای وضعیت واقعی تغییرات و یافته‌های فنی، سند `FOUNDATION_PROGRESS_20261210.md` مرجع مرحلهٔ جاری است.
