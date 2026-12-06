# Obtainium Link Bench

A small command-line helper for inspecting public GitHub release assets and making import links for official Obtainium. No account, API key, or APK download required. This is an independent utility, not an official Obtainium project.

Python 3.9+ and its standard library. Run from the repository root. Inspect a public repository without downloading any APK or opening an import:

```sh
python3 bench.py github https://github.com/ImranR98/Obtainium
```

Obtainium v1.7.5 publishes several flavors, so that command lists choices and exits 1. To specify the standard ARM64 release asset and expected package from upstream's build configuration:

```sh
python3 bench.py github https://github.com/ImranR98/Obtainium --asset app-arm64-v8a-release.apk --package dev.imranr.obtainium
python3 bench.py validate fixture-export.json --format json
python3 bench.py validate fixture-export.json --package org.example.demo
python3 test_bench.py -v
```

Stdout contains one share URI by default or one app object with `--format json`. GitHub inspection without an expected package prints evidence only. Diagnostics and evidence go to stderr. An error exits nonzero with empty stdout.

**Release selection.** Inspect the first 100 releases in GitHub API order. Skip drafts, releases without APKs, and prereleases unless `--prereleases` is set. Check the asset state, size and repository download URL. Report the GitHub-supplied digest when available. Choose a sole APK or a unique ARM64 filename among otherwise identical architecture variants. Use `--asset EXACT_NAME` on ambiguity. Selection describes the release metadata. Determining package identity, packaged native libraries and signer continuity requires separate APK evidence. The generated filter matches the exact filename, so rerun when upstream changes names, including embedded versions.

**Offline validation.** Supply a sanitized single GitHub app, a bare list, or an export with an `apps` array (schema 1 or 2). Select one ID in multi-app exports. The validator projects the official share fields and leaves the input file untouched. It checks the expected ID, repository URL, display strings, index type, source override and encoded settings. Supported settings are an empty object, boolean `includePrereleases`, and the bench's exact filename filter. Other source settings require separate review. Export history, global settings and cached asset URLs are omitted. Offline validation cannot establish current release availability, index suitability or package identity. CI URLs and DirectAPKLink are outside this version's scope.

**Compatibility reference.** Official Obtainium v1.7.5 emits `obtainium://app/<percent-encoded JSON>` with `additionalSettings` encoded as a JSON string. Its handler decodes the payload and wraps it in an apps list. The GitHub source applies the APK regex to asset names. The device ABI filter uses filename aliases, retains universal alternatives and favors an ABI match over a universal default. Bench uses conservative filename comparisons without querying a device. [Share serializer](https://github.com/ImranR98/Obtainium/blob/fe2479d751aba4c787661cfbd313c06db89e606c/lib/pages/apps.dart#L824) · [URI handler](https://github.com/ImranR98/Obtainium/blob/fe2479d751aba4c787661cfbd313c06db89e606c/lib/pages/home.dart#L210) · [Export reader](https://github.com/ImranR98/Obtainium/blob/fe2479d751aba4c787661cfbd313c06db89e606c/lib/providers/apps_provider_import_export.dart) · [GitHub release filtering](https://github.com/ImranR98/Obtainium/blob/fe2479d751aba4c787661cfbd313c06db89e606c/lib/app_sources/github.dart#L697) · [ABI selection](https://github.com/ImranR98/Obtainium/blob/fe2479d751aba4c787661cfbd313c06db89e606c/lib/services/apk_filter_service.dart#L75) · [Expected Obtainium package and flavors](https://github.com/ImranR98/Obtainium/blob/fe2479d751aba4c787661cfbd313c06db89e606c/android/app/build.gradle.kts#L57)
