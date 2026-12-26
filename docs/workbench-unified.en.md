# DeskBot Unified Workbench

The unified workbench puts creation, roles, shells, device state and publishing in one traceable flow. Open the [8782 workbench](http://127.0.0.1:8782/#overview) and move between modules without leaving the workspace.

![DeskBot expression and device publishing flow](images/expression-pipeline.svg)

## Pages

| Page | Purpose |
| --- | --- |
| Overview | Review the current role, device, resources and latest publication |
| Expression graph | Inspect semantics, resources, actions, mirroring and transitions |
| Library | Preview GIF, EAF, PNG and compiled round-display assets |
| My roles | Manage identity and expression mappings |
| Role editor | Adjust semantic, action and resource bindings |
| Shells | Choose a shell, confirm installation and sync its role form |
| Device connection | Inspect USB, network, live catalog and device receipts |
| Publish | Check capacity, build output, package and recovery point |
| Capture lab | Record magnetic, display and device samples |

The role page embeds the high-resolution layered preview. It reads the same DFM1 resources used by installation and supports entry, main action, exit, interruption, cancellation and per-expression mirroring.

## Language

Use `EN` and `中` in the top bar. The choice is stored in this browser and survives reloads and route changes. Page content, dynamic status, accessibility labels and the embedded layered preview follow the same language. The document `html lang` value is updated as well.

## Build and checks

```powershell
python scripts/build-deskbot-shell-workbench.py
python scripts/build-deskbot-shell-workbench.py --check
python scripts/check-workbenches.py
```

The builder injects shared styling, motion and language modules into `tmp/deskbot-shell-workbench-20261113/index.html`. `scripts/serve-shared-shell-workbench.py` can mount this page while keeping the existing USB owner and device bridge boundaries.

```mermaid
flowchart LR
    A[Overview] --> B[Expression graph]
    B --> C[Library]
    C --> D[Roles and shells]
    D --> E[Device connection]
    E --> F[Publish and recover]
    B -. embeds .-> G[Layered preview]
    A --> H[Capture lab]
```

The 4311 companion and shared-memory client remains a separate surface. It owns life, memory and XiaoZhi tools, while the 8782 workbench owns resource creation, device connection and installation.
