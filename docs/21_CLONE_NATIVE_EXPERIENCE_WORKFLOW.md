# Clone — native scroll, effects and interaction workflow

Date: 2026-12-14. This change follows the saved checkpoint `df7379d` on `main`.

## Shared implementation

The production Clone workflow uses the same paths for any URL. There are no Odama or Resend name checks, hard-coded selectors, cookie names or scene coordinates in these changes.

- B2 retains anonymous browser-negotiated HTML/resources and the observed public experience selection. Framework SSR boots from the original HTML rather than the already-mutated DOM. Next Flight relocation preserves UTF-8 byte framing and binary segments.
- B9 imports the captured frontend bundle through `use_source_snapshot`. Source scene/model/shader/decoder assets and scripts run locally; a still image is not accepted as active WebGL. No claim is made that an original runtime is an independently generated Three.js reconstruction.
- B10 waits for the captured experience before checking integration. Missing assets and JavaScript errors remain failures; observed source API reads are documented frontend dependencies, not copied server data.
- Before Master QA at B11, `native_experience` uses clean anonymous contexts, identical viewport/DPR, real wheel calibration and actual `scrollY`. Samples include quarter-screen intervals in the first four screens, section boundaries, the rest of the page and a reverse pass through the first scene.
- Native pointer probes check accessible stateful controls and media controls. Form submits and unclassified CTAs are excluded. Public internal anchor navigation is exercised in isolated tabs; authentication, purchase/action endpoints, query mutations, downloads and external destinations are excluded.
- Source/built evidence includes screenshots, native video, renderer/draw activity, video readiness, hover/state changes, keyboard live states and navigation outcomes. Empty/incomplete captures, wheel calibration failures and budget omissions cannot be labelled observed.
- Real interaction requests can reveal new public frontend assets. The response collector waits for requests to start and bodies to complete, rather than trusting an already-satisfied `networkidle` load state. Newly retained resources go into the source manifest; the graph returns through B8–B10, then repeats B11. The generated app is never manually patched. At most two such rebuild rounds are allowed; unfinished discovery remains unverified.
- Strict visual acceptance remains separate: measured foreground bounds, IoU, SSIM, temporal frames, exact displayed pixels and reference repeatability. Native observations do not certify every frame or a 100% clone. Loading/entrance before native readiness is not certified by the post-ready stepped-clock audit.

No authentication cookie jar, account storage, authorization headers or arbitrary API JSON are exported. The optional public experience preference is reconstructed from the selected public UI value, not opaque storage.

## Regression evidence

- Targeted source/reference/visual/native suite: **60 passed**.
- Shared graph/build/state/Clone/Creative plus native-to-stepped-clock test: **92 passed, 1 skipped**.
- Evidence endpoint file boundary/path traversal check: **1 passed**.
- The formerly failing interaction audio test now passes. The private JSON fixture remains excluded. An inert clone navigation anchor and an inactive/wrong renderer are deliberately detected as failures.

## Live evaluation

Fresh production run with regular Chromium: `workspaces/s-clone-odama-gpu-20261214/evaluation/`.

The first fresh run (`s-clone-odama-native-20261214`) was stopped during B2 after it exposed a browser-engine problem: the legacy headless shell selected SwiftShader on this host, whereas regular Chromium headless selected Apple M4 Pro Metal. It is retained with `ABORTED.json`, not presented as B12. All 394 network assets, including 14 audio files, were captured; its 58 fallback notes concern optional canvas stills. OpenRouter also returned HTTP 402 for vision, so semantic identification is not certified.

`run-workflow.py` instantiates the actual production `Deps` and `PipelineRunner`, uses its own SQLite checkpoints, real configured models and a new workspace. Existing installed npm dependencies are copied with APFS copy-on-write; generated source is not hand-edited. `code-version.json` records the imported source hashes. Full B1–B12 outcome and preview are recorded in `RESULT.json`, with incremental graph snapshots in `last-state.json` and `progress.jsonl`.

Status at the user-requested save checkpoint (2026-12-15): the GPU workflow stopped at **B10** after **653.1 seconds** with `networkidle` timeout; B12 was not reached. Preview: `http://localhost:3008/`. Reader completed in **46.1 seconds** (legacy run: 168.3), captured **338 resources including 14 audio files**, and had **zero network asset capture failures** (55 notes concern optional canvas fallbacks). Master visited **531/548** components; its status remains partial. Vision was unavailable because OpenRouter returned HTTP 402; the graph explicitly recorded rule fallback. Do not interpret this as a successful 100% clone.

The in-flight process imported its runtime before the later network-idle fix. That fix is now in code and regression-tested, but this full Odama workflow has not yet been rerun with it. The original source hashes and first outcome remain preserved.

## Note for the Creative owner

Shared hooks in `build/runtime.py` and `state_machine/graph.py` are guarded by Clone/source-snapshot state. Creative retains its normal navigation and QA flow. Its shared regression checks pass. This note documents the shared change without changing Creative design decisions.

## Browser engine correction

`clone/browser.py` selects regular Chromium (`channel="chromium"`) for anonymous Clone browser launches, including Reader, Master inventory, motion, scene capture, sketch, native comparison and strict visual acceptance. The Clone branch of the shared runtime (template or source snapshot) uses it for its own preview and checker; Creative and user-owned tabs keep their existing launch behavior. Reopened saved snapshots restore their Clone/experience metadata without rewriting the generated app. No global browser settings or system GPU settings change. No SwiftShader command-line override is forced. If only headless-shell is installed, install regular Chromium with `playwright install chromium`; `CHROMASWARM_CLONE_BROWSER_CHANNEL=shell` is an explicit legacy diagnostic override, not a silent fallback. The selected channel/version and actual WebGL renderer are recorded in evidence. Hardware availability is not assumed on other hosts.

Reference: [Playwright Chromium headless modes](https://playwright.dev/python/docs/browsers#chromium-new-headless-mode). The measured renderer identity is in the first run's `browser-probe.json`; its empty-page RAF counts are not a complex-scene performance benchmark.

GPU browser regression suite: **134 passed, 1 skipped** (Clone source/reference/scene/motion, shared build/graph and Creative). Additional final browser/native checks are recorded separately.

## Latest fixes and checks at the save checkpoint

- Source-snapshot B10/B11 only wait briefly for global network quiet, then continue with their independent document/experience, section, asset, JavaScript and visual gates. Continuous video or polling is recorded as a warning; page errors are not swallowed. Creative retains its previous network gate.
- Public static assets carrying only Next's `dpl` deployment cache key retain their original paths. Image-transform/content query parameters retain separate captured addresses. References without that cache key resolve to the same captured public file. [Next deploymentId behavior](https://nextjs.org/docs/app/api-reference/config/next-config-js/deploymentId).
- Non-asset JSON reads such as extensionless feature-flag endpoints are recorded as dependency paths only. Their response payloads are not exported. Non-document POST responses are not retained as assets.
- Final source/native suite after deployment-path handling: **32 passed**. Network-gate/browser/shared/Creative checks: **53 passed, 1 skipped**. Earlier final browser/native checks: **14 passed**. These suites overlap; their counts must not be summed as distinct tests.
- Resend's separate production Reader → B8 → B9 → B10 smoke test exposed the continuous-network timeout and additional hydration/static-asset problems. Its source baseline had no JavaScript or HTTP errors. The deployment-path fix has unit/browser regression coverage but has not yet been verified by rebuilding that live Resend bundle. Resend native comparison is separate evidence, not B1–B12 completion.

This checkpoint intentionally preserves unfinished work at the user's request before further fixes. Code is ready for review; live Clone success and complete animation/interaction acceptance remain outstanding.
