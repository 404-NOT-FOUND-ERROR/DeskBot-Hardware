# DeskBot Hardware

[简体中文](README.md) · English

**A companion that comes back to your desk with something that happened next.**

DeskBot is an ESP desktop-companion system built for agent-first development. The client lets one continuing individual live in a parallel fantasy world, absorbing observations, relationships and unexpected choices from real life. The firmware turns that life into voice, captions, expressions, gaze, touch responses and base motion. When the character wants a new form, Studio previews, compiles, installs and restores the resources while identity and memories continue across the shell change.

## See the idea in one glance

It begins with a small moment at the desk. You say something, the companion hears you, looks toward you, answers and keeps the moment in your shared life. A later observation may become a new preference in its world, then grow into a form it wants to try.

```mermaid
flowchart LR
    reality[Real-world input and owner conversation] --> client[Client · life and memory]
    client --> recent[Experiences · preferences · wishes]
    recent --> body[Companion body · sensing and expression]
    body --> voice[Voice · captions · expressions · gaze · motion]
    voice --> shared[The next moment together]
    recent --> studio[Studio · preview and compile]
    studio --> shell[Shell and character resources]
    shell --> confirm[Owner confirms installation]
    confirm --> body
```

The body, client and Studio keep clear state ownership while sharing life records and event receipts. Together they form a life that can continue.

## Three entry points

| Entry | What it shows |
| --- | --- |
| [ESPDesign visual workbench](artifacts/esp-design/index.html) | Capability map, scene contracts, feature templates, performance budgets, release records and agent execution |
| [Current mainline](docs/project-mainline.md) | Active firmware, client, expression and device evidence |
| [ESPDesign.md development standard](ESPDesign.md) | Shared rules for module lookup, state reuse, builds, installation and verification |

### A focus timer with Ulemii

Ask for a 25-minute reading timer on your phone. Tap Start and the face on your desk smiles with a short caption. Pause it on the round screen to take a call. Your laptop shows the same second when you return.

[Try the handoff](artifacts/esp-design/index.html#ulemii-focus) · [Integration](docs/ulemii-focus.md) · [Product roadmap](docs/ulemii-roadmap.md)

### Try a new pair of eyes

In the ESPDesign expression workbench, switch from Happy to Surprised and then Listening. The same player carries the performance through its entrance, main action, mid-performance change and exit. The edited motion becomes a declaration that both the browser preview and firmware build can read.

[![ESPDesign live expression workbench](docs/images/espdesign-motion.png)](artifacts/esp-design/index.html#motion-workbench)

**Two real-time characters** · [Open the offline workbench](artifacts/round-face-v2/characters.html) · [Acting and device measurements](docs/characters.md)

One **Playful** cue becomes two different stories. Crimson Night releases a bat and gets startled when it turns back. Dust Trail juggles a cigar, nearly drops it, then catches it with his moustache. They share semantics and voice input while keeping their own timing and props. Turn on **Simulate speech** to see the same audio move the eyes, mouth and whiskers. The [firmware skill](.agents/skills/deskbot-firmware-face/SKILL.md) covers motion formats, speech, partial redraws and device checks.

[![Crimson Night and Dust Trail reacting side by side](https://raw.githubusercontent.com/404-NOT-FOUND-ERROR/Real-time-ESP-reaction-workspace/main/artifacts/round-face-v2/duet-en.gif)](https://github.com/404-NOT-FOUND-ERROR/Real-time-ESP-reaction-workspace)

### Follow the path from asset to device

![DeskBot expression authoring, character editing, device connection and release path](docs/images/expression-pipeline.svg)

Expression authoring, character editing, device connection, release and recovery stay in one traceable flow. Each installation links its build artifact, device identity, boot identifier, readback and rollback point.

## Current mainline

The current line targets an ESP32-S3 N32R16 with a 360 × 360 round display, 16 MiB PSRAM, a C61 base and XiaoZhi voice. The field-tested baseline, `build-ef17oq_6`, passed installation readback, the five-step base check, the 16-step tool route, 12 expression dispatches and three voice rounds.

V2 sets time in dots and wraps progress around the rim. Compare it with the V1 glow style on the device in the interactive preview.

![Six round display studies](docs/round-ui/dials.png)

[Round display · Try V2 dots and V1 glow](docs/round-ui/index.html?lang=en) · [Migration spec](docs/round-ui/DESIGN.md)

| Capability | Current state |
| --- | --- |
| Daily tools | Memo, alarm, Pomodoro, wooden fish and character Studio share scene declarations and control contracts |
| Expression system | The realtime player keeps independent left/right eye timing and supports emotion changes, cancellation, gaze and base coordination |
| Voice path | XiaoZhi handles Chinese recognition, conversation and speech. Firmware owns session cleanup, the watchdog, captions and device presentation |
| Agent workflow | Capability registration, desktop preview, focused checks, build, installation readback and same-build device evidence are connected |
| Performance | 45 of 48 budget items pass. Three are carried into the next review and none are waiting for a sample |

The performance panel keeps the wooden-fish full-screen timing and two covered audio-frame gaps for the next comparison. The [baseline status](docs/baseline-status.md) and [same-build performance record](docs/firmware-performance-architecture.md) remain the source for device conclusions.

## How an agent works here

DeskBot places structure, behavior and evidence where an agent can read them quickly.

1. **Register capabilities**　Declare triggers, responses, state owners, resources, cancellation and receipts.
2. **Share scenes**　The layout JSON serves firmware drawing, desktop preview and browser checks.
3. **Start from a template**　Draft a new capability from Memo, Wooden Fish or Pomodoro and reuse controls, storage and test entry points.
4. **Build with focus**　Toolchain preflight, actual-source checks, first-error extraction and artifact summaries enter the task record.
5. **Verify the same build**　Build, installation readback, device identity, boot identifier, automatic regression, screen observation and three voice rounds stay tied to one version.

Start with the [development entry](DEVELOPMENT.md) and follow the [standardization roadmap](docs/agent-standardization-roadmap.md#接下来的开发顺序) to see each step in ESPDesign.

## The next part of the journey

The next iteration carries the engineering system closer to life at the desk.

- Connect touch, source-aware gaze, expressions, voice and base turning through one event.
- Keep reconnection, sleep, wake and long sessions traceable as part of daily life.
- Use a new companion feature to exercise the full path from one idea to a multi-module delivery.
- Let the client bring observations, choices and follow-up experiences back to the desk.
- Let a character wish move through Studio, shell fabrication and owner confirmation into a form you can touch.

Read the [product vision](docs/product-vision.md) and the [ideal journey](docs/deskbot-ideal-journey.md) for the complete experience.

## Historical records

The earlier E3f-9d.7 acceptance, layered-expression integration and release snapshot remain in the [November 29, 2026 release record](docs/publication-20261129.md) and the [expression integration archive](docs/layered-face-integration.md). They keep the timeline and rollback context visible for the current line.

## Quick start

```powershell
# Query a module, its interfaces, resources and checks
python scripts/dev-module.py device-memo check

# Check ESP-IDF and target-board compatibility
python scripts/idf-build.py doctor --recipe daily

# Run the desktop regression suite
python scripts/run-offline-checks.py
```

The firmware uses ESP-IDF 5.5.5. See [firmware/body/README.md](firmware/body/README.md) for the locked dependencies. Device installation uses one serial owner and records identity, readback, rollback and same-build acceptance.

## Repository map

| Directory | Contents |
| --- | --- |
| `firmware/body` | ESP32-S3 firmware and board configuration |
| `firmware/base` | C61 base protocol and historical additions |
| `protocol` | Body facts, character, shell, expression and USB contracts |
| `scripts` / `tests` | Builds, Studio, diagnostics and regression |
| `contracts` | Build, performance and scene contracts |
| `artifacts` / `docs` | Visual entry points, architecture, acceptance and roadmap |

## Related projects

- [DeskBot client](https://github.com/404-NOT-FOUND-ERROR/DeskBot)　Owns life, memory, world state and character evolution.
- [Espressif Mosaico](https://github.com/esp-mosaico)　A reference for agent-first hardware development.

## License and sources

New documentation, protocols and tools in this repository use [MIT](LICENSE). ESP-VoCat, XiaoZhi, ESP-IDF components, fonts and third-party animations keep their own licenses. See [THIRD_PARTY.md](THIRD_PARTY.md).
