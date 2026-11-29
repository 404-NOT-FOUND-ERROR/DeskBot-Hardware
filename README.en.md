# DeskBot Hardware

[简体中文](README.md) · [English](README.en.md)

**One continuing individual, with shared experiences taking physical form.**

Firmware and Studio built on ESP-VoCat. The client owns life, memory and growth; the device senses and expresses. Studio authors and installs presentation resources. Identity and relationships persist across shell changes; magnetic readings suggest candidates and the owner confirms installation.

## Progress · November 29, 2026

**The current milestone connects the companion page, voice and text to the same daily life.** Shared daily context is deployed, with 57 automated checks and 9 browser flows passed. Layered r8 and the alarm fix are installed; the expression workbench has passed host checks. XiaoZhi voice, shared memories, Wi-Fi touch and owner-confirmed shell changes have physical acceptance. See the [mainline](docs/project-mainline.md), [architecture](docs/architecture.md) and [current update](docs/publication-20261129.md).

| Area | Available now | Next |
| --- | --- | --- |
| Device | E3f-9d.7 daily interactions, cold boot and charging accepted; alarm fix installed and verified | Voice alarm acceptance, sustained use and battery feedback |
| Layered expressions | r8: 29 semantics, 480-to-360 scaling, complete performances, independent eyes, listening overlay and base insertion fixes | Physical r8 playback, overlay and base reconnection |
| Studio | GIF/EAF/PNG upload, mirroring, 360 preview, production-format compilation, capacity checks, paired installation and recovery | Physical browser installation and previous-version recovery |
| Body and client | USB/Wi-Fi expressions, touch records and installation synchronization; credential renewal and restore tested | Hotspot reconnection, actual login startup and sustained use |
| Voice and daily use | Voice sharing and corrected memories accepted; the page, XiaoZhi life tool and text prompts share daily context | Physical context queries, network expression mapping and recovery |
| Shell and growth | Owner-confirmed A/B installation accepted; simulated magnetic baseline saved; client develops autonomous life | Real shell fabrication, fitting and repeated calibration |

Current device: **E3f-9d.7 baseline + layered r8 + alarm fix**, 32 MiB Flash / 16 MiB PSRAM. Assets for 29 expression semantics use 3,993,973 B, leaving about 4.19 MiB in the 8 MiB partition; the App is 4,603,008 B. The implicit daily 08:00 alarm is disabled and persists across reboot. New alarm voice controls, physical r8 playback, browser installation/recovery and daily-context queries are scheduled for joint acceptance. [Expression integration](docs/layered-face-integration.md) · [Alarm management](docs/alarm-management.md)

## Studio and previews

![DeskBot daily integration, asset creation and device expression pipeline](docs/images/expression-pipeline.svg)

![Expression workbench with nodes, per-asset mirroring, circular preview and packaging](artifacts/base-insert-20261124/expression-workbench-desktop.png)

Workbench capture, November 24: choose an expression → upload → adjust mirroring → preview the full performance → package and install. Preview and installation use the same compiled resources.

| Entry | Purpose |
| --- | --- |
| [Layered expression preview](artifacts/layered-face-20261124-r8/index.html) | Current 29 expressions, independent eyes, interruption and exit |
| [Expression creation and replacement](docs/expression-pipeline.md) | Upload, trace the real pipeline, compile, install and restore |
| [Daily companion integration](docs/daily-companion-integration.md) | Shared identity, installed form and recent-life facts across page, voice and text |
| [Current Studio guide](docs/layered-face-integration.md) | Connection, resource preview, device playback and acceptance |
| [Historical DeskBot Studio preview](artifacts/deskbot-studio-e3d2-20261105/index.html) | Nodes, assets, characters, publishing, device state, snapshots and live catalogs |
| [Node previews](artifacts/expression-node-preview-e1-19-20261024/index.html) | Inspect animations, compare replacements and trace changed connections |
| [Character expression editor](artifacts/role-expression-workbench-e1-31-20261029/index.html) | Map expression semantics to resources per character |
| [Catalog and draft comparison](docs/deskbot-studio-e3d1-20261105.md) | 28 expression semantics, 18 EAF files, motion bindings and previews |
| [Live device catalog](docs/deskbot-studio-e3d2-20261105.md) | Paged reads in one USB session, complete digests and connection state |
| [USB guide](docs/deskbot-studio-e3c6-20261105.md) | Local startup, state queries and expression receipts |
| [Visualization index](docs/visualizations.md) | Previews, reviews and machine-readable reports |

Current local entries: [8782 Studio](http://127.0.0.1:8782/#connection), [expression creation](http://127.0.0.1:8782/expressions/), [layered expressions](http://127.0.0.1:8782/layered-face/) and [4311 companion and shared memories](http://127.0.0.1:4311/companion). Studio uses one USB owner. The daily background service combines XiaoZhi tools, the original store, touch and Wi-Fi expressions. The client has its [own repository](https://github.com/404-NOT-FOUND-ERROR/DeskBot).

Public HTML previews open directly. These commands start the older E3d2 public preview at 8772:

```powershell
python -m pip install -r tests/requirements-body-facts-validation.txt
& .\scripts\start-deskbot-studio-e3d2.ps1
```

The start script checks Offline Python and the IDF Python with pyserial. On another computer, use `serve-deskbot-studio-e3d2.py --public --serial-python <Python path with pyserial>`. The page retains official previews, the historical E1.18 snapshot and a separate live catalog. Asset provenance and licenses are listed in [THIRD_PARTY.md](THIRD_PARTY.md).

## Product flow

```mermaid
flowchart LR
    A[Owner and real-world input] --> B[Client: one continuing individual]
    B --> C[Voice / captions / expressions / motion]
    C -->|Actual interaction and results| B
    B --> D[Experiences / preferences / wishes]
    D --> E[Discuss design / parametric CAD / print]
    E --> F[Owner confirms installation and presentation]
    F --> B
    W[Studio] --> E
    M[Magnetic candidates / manual entry] --> F
```

This is the full product target. The client develops autonomous life and growth; this repository owns sensing, expression execution, role resources and fabrication tools.

## Development sequence

1. **Connect daily expression**: expand network emotion mapping and coordinate conversation, menus and life events; verify cancellation and reconnection. Jointly accept daily context, r8, alarms and asset installation/recovery.
2. **Stabilize daily operation**: test hotspot recovery, login startup, sustained use and battery/charging feedback.
3. **Deploy a persistent service**: verify dependencies, archive isolation, recovery and cost, then migrate the background service beyond the development computer.
4. **Connect life and wishes**: jointly validate actual experiences, preferences and wishes with the client, then discuss appearance.
5. **Adopt a physical form**: parametric shell, print/fit checks, matching role assets and owner-confirmed installation, preserving the same life.

Each increment follows scope → offline tests → isolated builds and comparisons → backup/deployment → physical acceptance. See the [development plan](docs/development-plan-20261104.md), [architecture](docs/architecture.md) and [action guide](docs/development-pipeline-20261102.md).

Development uses one serial owner. Versions, resources and recovery entries are listed in [baseline status](docs/baseline-status.md). GitHub updates follow larger stable milestones.

## Development checks

```powershell
python scripts/check-publication.py
python scripts/run-offline-checks.py
```

Portable checks use Python 3.11+; native C/C++ tests require a compiler. Firmware uses ESP-IDF 5.5.5; see [firmware/body](firmware/body/README.md). On the development Windows machine, run `scripts/preflight-deskbot-toolchain.ps1` first. Tests, builds, installation records and physical acceptance are recorded separately.

| Directory | Contents |
| --- | --- |
| `firmware/body` / `firmware/releases` | S3 firmware, locked dependencies and N32R16 target |
| `firmware/base` | Historical C61 additions and upstream references |
| `protocol` | Body facts, shells, characters, expressions and USB contracts |
| `scripts` / `tools` / `tests` | Builds, Studio, diagnostics and regression tests |
| `artifacts` / `docs` | Public previews, results, architecture and plans |
| `gateway` | Early client connection prototype |

Historical source and acceptance records remain archived. Current firmware, recent recovery and build inputs stay local. Retired trial firmware, old rollback payloads and caches were removed, recovering **23.88 GiB** on D:. [Cleanup](docs/cleanup-20261128.md) · [Current update](docs/publication-20261129.md) · [Previous publication](docs/publication-20261127.md)

## Licensing

New project documentation, protocols and tools use [MIT](LICENSE). ESP-VoCat, XiaoZhi, ESP-IDF components, fonts and third-party animations retain their licenses; see [THIRD_PARTY.md](THIRD_PARTY.md).
