# What works and what would prove the next step

[Overview](../README.md) · [Workspace design](11-workspace.md) · [Short Russian post](publication.ru.md)

## Reproducible baseline · 17 December 2026

At [555d638](https://github.com/maerolove/gas-gos-gus/commit/555d638), a clean local checkout passed **145 tests** and `python tools/grace_check.py`. The [demo](../demo.py) ran with its test issuer enabled, queued an echo task and returned HTTP 200 for both state and text. No second executor took the task. These are local results, not a claim about current CI or deployed services.

| Available in the prototype | Boundary |
| --- | --- |
| Signed node manifests, artifacts and action receipts | A receipt for a **hub action** is not a signed result from a separate machine. |
| Small intent classifier, Rust/WASM experiment and typed actions | No general-purpose LLM planner. Cross-runtime weight parity still needs reproducible test vectors. |
| Task queue, CLI, API and Telegram integration code | A Telegram account is not a physical node. The current status view is not a browser executor. |
| Authorization and [runner checks](../gnu/tests/test_runner_failclosed.py) | Test token issuance is disabled by default. The prototype is not ready for untrusted public workloads. |

## Roadmap by acceptance test

Each row below describes **planned work**. A passing unit test alone cannot close a multi-device milestone.

| Milestone | What a reviewer should be able to reproduce |
| --- | --- |
| **1 · Trusted handoff** | Bind a node key to an owner. Verify signed requests, reject replays after restart and record the task result and executor receipt together. A retry must not create a second completion. |
| **2 · Two independent machines** | Submit from a PC, execute on a server, verify the signer's key and artifact digest on the PC. Disconnect the server: no silent local fallback. |
| **3 · A usable workspace** | Open the same permitted work through Telegram, a browser link and an installed web app. Distinguish each device, inspect resource limits, start a WASM job on a consenting active browser and observe it become unavailable after suspension. |
| **4 · Intent to action** | A known command runs without a model. A model-proposed plan must pass schema, permission and budget checks before any action. Declining approval must leave the target unchanged. |
| **5 · Shared inference and development** | Route independent requests across providers. Give a build and a verification job the same Git revision. Compare cost, latency and acceptance against a single-machine baseline. |

**Separate research track:** evaluate low-level runtimes such as [llm.asm](https://github.com/alesha-pro/llm.asm), adaptive placement and a modular physical GUS. A third-party demo is not an integrated GAS benchmark.

## Follow the evidence

- [Local setup and demo](../README.md#quick-start) · [CI runs](https://github.com/maerolove/gas-gos-gus/actions/workflows/tests.yml) · [Security boundaries](04-security.md)
- [Agent experiments](06-agents-multiplex.md) · [Compatibility draft](compat/herness-provider.md) · [Related work](03-projects.md)
- Historical notes, **not current instructions**: [16 December roadmap](02-archive-2026-12-16.md) · [status snapshot](09-status-2026-12-16.md) · [earlier README](../README.legacy.ru.md)
