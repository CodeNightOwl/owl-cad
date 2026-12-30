# Owl-cad

[中文](README.md) | **English**

GitHub repository: <https://github.com/CodeNightOwl/owl-cad>

> Owl-cad is a self-hosted **AI-driven 3D CAD workbench**: describe what you need in natural language, or start from a parametric template, and get manufacturable plastic enclosures, sheet-metal parts and mechanical components — complete with 3D models, 2D engineering drawings, sheet-metal flat patterns, BOM and manufacturability reports.

![Workspace](docs/images/workspace.png)

Tech stack: **Python + FastAPI + build123d (OpenCASCADE)** on the backend, **Vue 3 + TypeScript + Three.js** on the frontend, SQLite for storage. Multi-user, versioned, read-only sharing, PWA app shell and self-hosted deployment with systemd / Nginx.

> The internal codename is `cadforge`. To stay compatible with existing data and configuration, environment variables (`CADFORGE_*`), the database filename and some internal identifiers keep the `cadforge` prefix, while the product name is **Owl-cad** (v1.5.0).

---

## Table of contents

- [Highlights](#highlights)
- [Features in detail](#features-in-detail)
  - [1. Accounts, multi-user and security](#1-accounts-multi-user-and-security)
  - [2. Projects and versions](#2-projects-and-versions)
  - [3. Five modeling categories](#3-five-modeling-categories)
  - [4. 40 built-in parametric templates](#4-40-built-in-parametric-templates)
  - [5. My templates and code templates](#5-my-templates-and-code-templates)
  - [6. AI chat modeling](#6-ai-chat-modeling)
  - [7. Concept mode](#7-concept-mode)
  - [8. Parametric script editor](#8-parametric-script-editor)
  - [9. Parameters panel](#9-parameters-panel)
  - [10. Floating feature tree with click-to-highlight](#10-floating-feature-tree-with-click-to-highlight)
  - [11. 3D viewport: orbit/pan/zoom and face & edge picking](#11-3d-viewport-orbitpanzoom-and-face--edge-picking)
  - [12. 2D engineering drawings (SVG / DXF / PDF)](#12-2d-engineering-drawings-svg--dxf--pdf)
  - [13. Sheet-metal flat patterns](#13-sheet-metal-flat-patterns)
  - [14. Export formats at a glance](#14-export-formats-at-a-glance)
  - [15. Version compare and restore](#15-version-compare-and-restore)
  - [16. Analysis panel: DFM, cost, smart reports](#16-analysis-panel-dfm-cost-smart-reports)
  - [17. Material and process libraries](#17-material-and-process-libraries)
  - [18. Share links, QR codes and public read-only pages](#18-share-links-qr-codes-and-public-read-only-pages)
  - [19. API tokens and activity log](#19-api-tokens-and-activity-log)
  - [20. Project backup, export and import](#20-project-backup-export-and-import)
  - [21. Batch generation](#21-batch-generation)
  - [22. Command palette, themes and mobile](#22-command-palette-themes-and-mobile)
  - [23. Engineering calculators](#23-engineering-calculators)
  - [24. Importing external models (STEP/STL)](#24-importing-external-models-stepstl)
  - [25. Webhook notifications](#25-webhook-notifications)
  - [26. MCP Server integration](#26-mcp-server-integration)
  - [27. Advanced editing studio (v1.3)](#27-advanced-editing-studio-v13)
  - [28. Manufacturing and engineering extension suite (v1.5)](#28-manufacturing-and-engineering-extension-suite-v15)
- [Interface tour](#interface-tour)
- [Quick start](#quick-start)
- [Configuration and environment variables](#configuration-and-environment-variables)
- [Modeling script model and sandbox](#modeling-script-model-and-sandbox)
- [Project structure](#project-structure)
- [HTTP API overview](#http-api-overview)
- [Deployment guide](#deployment-guide)
- [Tests](#tests)
- [Example scripts](#example-scripts)
- [FAQ](#faq)
- [Security recommendations](#security-recommendations)
- [Third-party components](#third-party-components)
- [License](#license)

---

## Highlights

| Capability | Description |
|---|---|
| Natural-language modeling | Connect any OpenAI-compatible endpoint (e.g. DeepSeek); describe dimensions, structure and purpose and Owl-cad writes a manufacturable CAD script and runs it. On failure the error is fed back to the AI for an automatic fix. |
| Template-driven | 40 ready-to-use parametric templates covering plastic enclosures, sheet metal, turned parts, standard fasteners, brackets and general parts — every parameter is adjustable. |
| Engineering calculators | 6 built-in design checks: bearing life, bolt torque, shaft torsion, gear check, spring check and beam deflection — with results, calculation steps and a verdict. |
| Quotation export | Quotation PDF and CSV generated for the selected material / process / infill / batch size, also packed into the complete ZIP. |
| External model import | Import STEP / STL models as new projects for 3D viewing, analysis, drawings and export. |
| Automation | Activity events pushed to Webhooks (HMAC-signed); a stdio MCP Server exposes the whole API to AI clients. |
| Advanced editing studio | Click **Edit** in the workspace to open a 27-tab editing suite (floating on the left with live preview in the main 3D view; the right pane collapses to the right): direct feature parameter edits, dimension variables, direct face/edge editing, configuration tables, constrained sketches, assembly and mates, sheet-metal bend tables, mesh repair, collaboration branches and comments, drawing annotations, AI change previews, live appearance tuning, plus the v1.5 process tabs (mold DFM, 3D printing, nesting/CAM, standard parts, tolerance stack-up, FEA, topology/lattice, ECAD fit, 2D/image import, advanced drawings, motion GIF, real-time collaboration, sheet-metal forming). |
| Manufacturing & process suite (v1.5) | End-to-end manufacturing coverage: injection-molding DFM, 3D-print orientation & slicer estimates, 2D nesting and G-code toolpaths, standard parts library (profiles/bolts/bearings, …), tolerance stack-up (WC / RSS / Monte Carlo), linear-elastic FEA, topology optimization and lattice infill, KiCad board-to-enclosure fit checks, SVG/DXF profile and photo-to-relief/nameplate import, advanced drawings with sections/detail views/GD&T, assembly motion GIF, WebSocket multi-user collaboration, sheet-metal forming checks (louvers/bridges/PEM/countersink/reliefs) and unfolding |
| Feature tree visualization | A UG/ProE-style floating feature tree lists add, cut, modify, base and assembly parts; click a node to highlight the feature in 3D. |
| Face / edge picking | Click any planar face, cylindrical face or edge in the 3D viewport to see its type, area, normal, diameter, height or length. |
| Drawings and flat patterns | Automatic 2D drawings with front/top/right/isometric views (SVG, DXF R2010, PDF); sheet-metal parts unfold into DXF/SVG flat patterns. |
| Many export formats | STL, STEP, 3MF (including colored), GLB, glTF, USDZ, OBJ+MTL, DXF, SVG, PDF, BOM CSV, quotation CSV/PDF and a complete ZIP package, with AR / 3D viewing on public share pages. |
| Manufacturability analysis | Engineering estimates for 19 materials and 6 processes: cost, mass, machining time, overhang ratio, DFM checks and a 0–100 score, plus review reports / process sheets in Markdown. |
| Read-only sharing | Time-limited public links with QR codes — view the model and download files without signing in, with no script source exposed. |
| Self-hosted | Single-node SQLite, no external services; everything except AI calls works fully offline. |
| Mobile & PWA | Responsive layout with segmented 3D/Chat/Versions/Specs views on phones; installable PWA with an offline app shell (never caches API data). |

---

## Features in detail

### 1. Accounts, multi-user and security

- On first start a default administrator `admin` / `admin123` is created (configurable or disableable via environment variables); the login page is pre-filled with a hint. **Change the password from the user menu in the top-right after first login.**
- New users can register (`POST /api/auth/register`), log in, view their profile and change passwords.
- Authentication uses JWT Bearer tokens (30-day TTL by default). Each user can only access their own projects, templates, tokens and shares; administrators can view the site-wide activity log.
- **API tokens** can be created for scripts and automation (see [section 19](#19-api-tokens-and-activity-log)).

![Login](docs/images/login.png)

### 2. Projects and versions

- The dashboard "My projects" lists all projects with search, backup import, activity log, API token management, create-from-template and new-project actions.
- Every generation, edit or parameter change creates a **new version** (v1, v2, …). Historical versions keep their model files, script source, feature tree, parameters and notes and can be restored at any time (`POST /api/projects/{pid}/restore`).
- Projects can be renamed and deleted; the version list shows each version's origin (template parameters, parameter tweak, AI chat, …).

![Dashboard](docs/images/dashboard.png)

![Versions panel](docs/images/versions.png)

### 3. Five modeling categories

The category determines the AI system prompt and the modeling libraries available:

| Category | Icon | Use cases | Concept mode |
|---|---|---|---|
| `plastic_enclosure` Plastic enclosure | box | Injection-molded / 3D-printed electronics enclosures: fillets, uniform wall, screw bosses, ribs, vent grilles, port cutouts, lid rabbet | Yes |
| `sheet_metal` Sheet metal | layers | Bent parts in cold-rolled steel / stainless / aluminium: boxes, brackets, chassis, control cabinets, covers; generates flat-pattern DXF and bend data | Yes |
| `mechanical` Mechanical parts | gear | Machined parts and standard fasteners: flanges, shafts, bushings, gears, pulleys, couplings, bearing blocks, heat sinks, nuts, L-brackets; built-in GB standard tables | — |
| `bracket` Brackets / structures | wrench | L / U mounting brackets, wall plates, motor mounts, gussets, adjustable brackets | — |
| `general` General parts | cube | Phone stands, fixtures, jigs, knobs and handles, organizers, ornaments — anything else | — |

### 4. 40 built-in parametric templates

The template library is organized by category. All 40 built-in templates define parameters; click "Use template" to generate the first version with defaults and then tune it in the Parameters panel.

**Plastic enclosure (3)**

| ID | Name | Description |
|---|---|---|
| `pe_box` | Plastic enclosure (open + screw bosses) | Rounded hollow enclosure with four M3 screw bosses, optional USB-C cutout and side vent grilles |
| `pe_plain` | Rounded hollow enclosure | Plain rounded hollow shell (no internal features) — a quick starting point for any enclosure |
| `pe_closed` | Closed enclosure (with rabbeted lid) | Body + rabbeted lid as one closed enclosure |

**Sheet metal (4)**

| ID | Name | Description |
|---|---|---|
| `sm_box` | Sheet-metal box (with flat pattern) | Open bent box; generates a cross-shaped flat pattern DXF/SVG, optional mounting holes in the base |
| `sm_lid` | Sheet-metal cover plate | Rounded rectangular plate with mounting holes (lid, top panel or mounting plate) |
| `sm_lbracket` | L-bent part | Base + upright L-bend sheet-metal part with bend radius and mounting holes |
| `sm_ubracket` | U-bent part | Base + two side walls U-bend sheet-metal part |

**Mechanical — turned parts and structures (8)**

| ID | Name | Description |
|---|---|---|
| `mech_flange` | Necked flange | Central bore + neck + bolt-hole circle flange |
| `mech_shaft` | Stepped shaft | 2–3 stepped sections with chamfered ends, optional keyway (looked up from GB tables) |
| `mech_gear` | Spur gear | Involute spur gear: module, teeth, face width, bore, hub |
| `mech_pulley` | V-belt pulley | Single/multi-groove V-belt pulley with hub, optional keyway |
| `mech_coupling` | Clamp coupling | Rigid clamp coupling with clamping slit and locking screw holes |
| `mech_bushing` | Bushing / sleeve | Chamfered bushing with optional flange |
| `mech_bearing_block` | Pillow block bearing unit | Bore and inner width derived from the bearing designation; foot mounting holes |
| `mech_heat_sink` | Heat sink | Base plate + evenly spaced vertical fins |

**Mechanical — standard parts (21)**

| ID | Name | Description |
|---|---|---|
| `mech_nut` | Hex nut | GB/T 6170 — across-flats and thickness looked up automatically, tapped-hole pilot bore |
| `mech_washer` | Flat washer | Plain flat washer |
| `mech_spacer` | Spacer | Cylindrical spacer without chamfers |
| `mech_shcs` | Hex socket head cap screw | GB/T 70.1 (simplified) — head diameter, head height and hex socket size looked up automatically |
| `mech_hex_bolt` | Hex head bolt | GB/T 5782 (simplified, plain shank) — across-flats and head height looked up automatically |
| `mech_pin` | Dowel pin | GB/T 119.1 cylindrical pin with chamfered ends |
| `mech_key` | Parallel key (type A) | GB/T 1096 round-ended key with custom width × height × length |
| `mech_oring` | O-ring | Torus O-ring; enter inner diameter and cross-section |
| `mech_spring` | Helical compression spring | Constant-pitch spring (circle swept along a helix); exports as STEP solid |
| `mech_bearing` | Deep-groove ball bearing (simplified) | GB/T 276 — bore, OD and width from the designation; inner/outer rings and balls for visualization/assembly |
| `mech_collar` | Shaft collar | Collar with a radial set-screw pilot hole for axial location |
| `mech_hinge` | Butt hinge | Two leaves + knuckles + pin (with mounting holes) for enclosure doors/lids |
| `mech_leveling_foot` | Leveling foot | Round base + threaded stud + hex lock nut; nut size looked up from the thread size |
| `mech_handle_u` | U-handle | Bent round-bar U-handle (right-angle simplified) with base washers |
| `mech_timing_pulley` | Timing belt pulley (simplified) | Straight-tooth timing pulley from OD / width / tooth count, with bore and hub |
| `mech_circlip` | External circlip (simplified) | GB/T 894 shaft retaining ring (open ring); inner/outer diameter, thickness and gap |
| `mech_tnut` | T-nut | Hammer nut for aluminium extrusions / 3D printing (rectangular flange + square boss + pilot hole) |
| `mech_standoff` | Hex standoff | Hex spacer / brass standoff; across-flats and pilot bore looked up from the thread size |
| `mech_rack` | Gear rack | Straight-tooth rack (rectangular teeth); pitch and total length derived from module and tooth count |
| `mech_knob` | Knurled thumb knob | Straight-knurled knob (multi-sided prism approximation) with optional center bore |
| `mech_taper_pin` | Taper pin | GB/T 117 taper pin, 1:50 taper, generated from small-end diameter and length |

**Brackets / structures (2)**

| ID | Name | Description |
|---|---|---|
| `br_l` | L-bracket (with gusset) | Base + upright + triangular gusset, optional slotted adjustment holes |
| `br_plate` | Mounting plate | Rounded rectangular plate with corner or bolt-circle holes and an optional center hole |

**General parts (2)**

| ID | Name | Description |
|---|---|---|
| `gen_phone_stand` | Desktop phone stand | Base + front lip + reclined backrest with a cable cutout |
| `gen_tray` | Multi-compartment tray | Rounded organizer box divided into NX×NY compartments |

![Template library](docs/images/templates.png)

### 5. My templates and code templates

- **Save as my template**: any project's current version can be saved as a personal template (`POST /api/projects/{pid}/save-template`) and regenerated later from the "My templates" section with custom parameters.
- **New code template**: write a parametric script directly in the template library and save it as a template (`POST /api/user-templates`) to turn frequently used structures into reusable templates.
- **Template packs (`.owlpack`)**: "Export template pack" bundles all your templates into one `.owlpack` JSON file (`format: owlpack`); "Import template pack" loads such a file in bulk (up to 120 templates / 20 MB). Same-name templates are skipped first and can be overwritten after confirmation (`overwrite: true`) (`GET /api/user-templates/export?download=1`, `POST /api/user-templates/import`). Every template script is validated in the sandbox before it is stored.
- User templates can be deleted; built-in templates are read-only.

### 6. AI chat modeling

- In the right-hand "Chat" tab, describe your requirement in natural language (e.g. "a 90×55×22 mm remote-control back shell, 2 mm wall, four M3 screw bosses, USB-C cutout on top"). The AI writes a parametric script using the category's prompt and modeling libraries, which runs in the sandbox and returns the model, feature tree and explanation.
- **Auto-fix**: if execution fails or geometry checks fail (size, watertightness, volume, …), the error is fed back to the AI for one retry (`MAX_ATTEMPTS = 2`).
- Follow-up messages modify the current version's code incrementally; each turn produces a new version without overwriting history.
- Without AI configured, chat is unavailable, but templates, the Parameters panel, manual scripting, analysis and exports all work offline.

### 7. Concept mode

For **plastic enclosure** and **sheet metal** categories, a chat request first returns several concept cards (ConceptCard) with a description, a preview render and estimated dimensions. Pick the concept you like and click "Confirm" (`POST /api/projects/{pid}/concepts/{cid}/confirm`) to generate the final precise model — so generation budget isn't spent on the wrong direction.

### 8. Parametric script editor

- The "Script" button in the workspace top bar opens the current version's parametric script (build123d Python).
- Available libraries: `build123d`, `cadlib`, `sheetlib`, `mechlib`, `gb` and the standard `math` module. Assign the final solid to `result`; sheet-metal parts may additionally assign `flat` (the unfolded solid). Scripts run in a secure sandbox.
- Edit and run to create a new version (`POST /api/projects/{pid}/run`) — ideal when you need fine control.

![Parametric script editor](docs/images/script-editor.png)

### 9. Parameters panel

- Numeric constants at the top level of the script (e.g. `L = 90.0`, `WALL = 2.0`) are parsed into sliders/inputs — the remote-control back shell exposes 14 parameters.
- Confirm a change to rebuild and create a new version (`POST /api/projects/{pid}/params`) without calling the AI again.

![Parameters panel](docs/images/params.png)

### 10. Floating feature tree with click-to-highlight

- The feature tree floats on the left of the workspace like a UG/ProE model tree; it shows feature types (add, cut, modify, base/part) and hierarchy.
- Expand/collapse, collapse all, clear highlight and re-parse are supported; assemblies are grouped per part.
- **Click a node to highlight the corresponding feature in color in 3D**; click again to clear, or use "Clear highlight" to restore the original appearance.
- The backend generates a highlighted STL per feature (`tree/hl/{sid}.stl`), so the frontend needs no geometry rebuild.

![Feature tree](docs/images/feature-tree.png)

![Feature tree click-to-highlight animation](docs/animations/feature-tree.gif)

### 11. 3D viewport: orbit/pan/zoom and face & edge picking

- Mouse: **left-drag to orbit, right-drag to pan, wheel to zoom**; touch: one-finger orbit, pinch to zoom/pan, tap to pick. Z axis up.
- **Hover pre-highlight**: moving over a face or edge highlights it immediately.
- **Click to pick**: select and show a floating info bar below the viewport; click empty space to clear:
  - **Planar face**: area (mm²), normal (e.g. +Z), part `k/n`
  - **Cylindrical face**: area, diameter Ø, height, axis, part
  - **Edge**: type (line/arc, …), length (e.g. 28 mm)
- In assemblies (remote control, camera) faces and edges of any part can be picked and the owning part index is shown.
- Toolbar: reset, wireframe, edge lines, annotations, auto-rotate, screenshot, fullscreen, plus top/bottom/left/front/right/back/isometric preset views.
- The backend delivers face/edge attribution and edge points as a compact binary `pick.bin` (`CFPK`), and the frontend does pure GPU picking — smooth even on large models.

![Planar face picked](docs/images/pick-plane.png)

![Cylindrical face picked](docs/images/pick-cyl.png)

![Edge picked](docs/images/pick-edge.png)

![3D picking animation](docs/animations/pick.gif)

![Auto-rotate animation](docs/animations/orbit.gif)

### 12. 2D engineering drawings (SVG / DXF / PDF)

- The "2D drawing" button opens a drawing modal: automatic **front, top, right and isometric views** with overall dimensions and main hole diameters annotated.
- **3D section preview**: the "section" button on the 3D toolbar clips the model live along the X / Y / Z plane (slider or exact coordinate, optionally keeping the other side); the cut outline is highlighted in yellow.
- **Single-sheet section drawing**: the "section" button in the workspace top bar cuts the model exactly along X / Y / Z (plane–triangle mesh intersection) and produces an A3 single-sheet 2D section drawing with 45° hatching, outline, overall dimensions, section area and title block — downloadable as SVG / DXF / PDF, synced with the 3D section position.
- **Advanced drawing (UG-style 3D → 2D)**: the "advanced drawing" button in the top bar (or the studio tab of the same name) builds a multi-sheet drawing: front/top/right/isometric views, an A—A section with exact outline and 45° hatching (positioned by ratio or by coordinate in mm, custom cutting-plane normal supported), detail view, hole table, GD&T, technical notes and BOM — downloadable as SVG / DXF / PDF.
- Exports:
  - `drawing.svg` — vector drawing for browser viewing and printing
  - `drawing.dxf` — AutoCAD R2010 DXF (generated with ezdxf, real dimension entities)
  - `drawing.pdf` — PDF drawing
  - `drawing.json` — drawing data for further development

![2D engineering drawing](docs/images/drawing.png)

### 13. Sheet-metal flat patterns

- Sheet-metal templates and AI scripts can set `flat` (the unfolded solid) alongside `result`.
- `flat.dxf` and `flat.svg` are produced automatically; the "Flat pattern" / "DXF" buttons in the workspace preview and download them, including bend lines, holes and outer contour.

![Sheet-metal flat pattern](docs/images/flat-pattern.png)

### 14. Export formats at a glance

| File | Description |
|---|---|
| `model.stl` | Triangle mesh for 3D printing/viewing |
| `model.step` | STEP AP214 solid for SolidWorks / UG / Fusion and other CAD tools |
| `model.3mf` | 3MF model (written with lib3mf) |
| `flat.dxf` / `flat.svg` | Sheet-metal flat pattern (sheet-metal parts only) |
| `drawing.svg` / `drawing.dxf` / `drawing.pdf` / `drawing.json` | 2D drawing |
| `bom.csv` | BOM (version, name, volume, surface area, bounding box, mass estimate, …) |
| `quote.csv` / `quote.pdf` | Quotation with cost breakdown for the chosen material, process, infill and batch size (see [section 16](#16-analysis-panel-dfm-cost-smart-reports)) |
| `package.zip` | Complete package of all outputs above (including quotation CSV / PDF) for archiving and hand-off |

The "More" menu also contains "Save as my template" and "Export project backup".

![More export menu](docs/images/export-menu.png)

### 15. Version compare and restore

- The "Compare" button opens the compare modal where any two versions can be selected (e.g. v1 template parameters vs v2 adjusted parameters).
- Comparison includes: 7 metric rows (bounding box, volume, surface area, mass, …), changes in hole/cylinder counts, parameter changes and a line-by-line **script diff**.
- Any historical version can be restored as a new version.

![Version compare](docs/images/compare.png)

### 16. Analysis panel: DFM, cost, smart reports

The "Analysis" tab on the right provides engineering estimates and manufacturability checks (`GET /api/projects/{pid}/analysis`):

- **Manufacturability score**: 0–100 ring score (e.g. 78 "Needs attention") summarizing critical/warning/info/pass DFM items.
- **Material & process**: choose from 19 materials and 6 processes (e.g. ABS + FDM), with FDM infill and injection batch size inputs.
- **KPI estimates**: estimated cost, mass, machining time, surface area, overhang ratio.
- **DFM checklist**: concrete issues and suggestions grouped by severity (overhangs, wall thickness, deep holes, …).
- **Smart reports**:
  - "Review report" (`POST /api/projects/{pid}/review`) and "Process sheet" (`POST /api/projects/{pid}/process-doc`) produce Markdown;
  - with AI configured, the LLM writes them (modal badge "AI generated"); otherwise a built-in rule template is used (badge "Local rules");
  - one-click copy or download as `.md`.
- At the bottom of the panel you can also export the current version's PDF drawing, 3MF, BOM CSV, quotation PDF / CSV and complete ZIP package.
- **Quotation (PDF / CSV)**: generated for the currently selected material / process / infill / batch size (`GET /api/projects/{pid}/versions/{v}/quote.pdf|quote.csv?material=&process=&infill=&batch=`). It lists project and version, material and process, mass, material cost, processing cost, unit cost, batch total and validity notes; the PDF is a formal one-page layout and the CSV imports easily into spreadsheets.

![Analysis panel](docs/images/analysis.png)

### 17. Material and process libraries

**Materials (19, `GET /api/materials`)**

| Group | Material | Density g/cm³ | Ref. price CNY/kg | Notes |
|---|---|---|---|---|
| 3D printing | PLA | 1.24 | 120 | Easy to print, good accuracy, ~55 °C heat resistance |
| 3D printing | PETG | 1.27 | 140 | Tough, chemical resistant, good for functional parts |
| 3D printing | ABS | 1.05 | 130 | Impact resistant, sandable, prone to warping |
| 3D printing | TPU 95A | 1.21 | 320 | Flexible elastomer |
| 3D printing | Nylon PA12 | 1.01 | 480 | High strength, wear resistant |
| 3D printing | PC | 1.20 | 260 | High heat resistance, clear option available |
| 3D printing | Photopolymer resin | 1.15 | 260 | Fine surface, good detail |
| Injection | PP (injection) | 0.91 | 14 | Flex-fatigue resistant, low cost, high shrinkage |
| Injection | ABS (injection) | 1.05 | 20 | Most common enclosure material |
| Injection | PC (injection) | 1.20 | 32 | High strength, transparent |
| Injection | POM (acetal) | 1.41 | 38 | Low friction, dimensionally stable |
| Sheet | Acrylic PMMA | 1.19 | 36 | Transparent, easy to laser cut |
| Metal | 6061 aluminium alloy | 2.70 | 34 | General CNC aluminium, anodizable |
| Metal | 5052 aluminium sheet | 2.68 | 32 | First choice for sheet metal, good bendability |
| Metal | 304 stainless steel | 7.93 | 24 | Corrosion resistant, harder to machine |
| Metal | Q235 carbon steel | 7.85 | 6 | Low-cost structural steel |
| Metal | H62 brass | 8.50 | 68 | Free-machining, good conductivity |
| Metal | T2 copper | 8.96 | 88 | Excellent thermal/electrical conductivity |
| Metal | TC4 titanium alloy | 4.51 | 260 | High specific strength, hard to machine |

**Processes (6)**

| Process | Estimation basis |
|---|---|
| FDM 3D printing | 0.4 mm nozzle / 0.2 mm layer / 60 mm/s, adjustable infill |
| SLA resin printing | 0.05 mm layer estimate |
| CNC milling | 3-axis machining center at CNY 90/h (labor included) |
| Injection molding | Mold cost amortized over a 1000-piece batch |
| Sheet metal (laser + bending) | Laser cutting + bending estimate |
| Turning (CNC lathe) | CNC lathe at CNY 80/h |

### 18. Share links, QR codes and public read-only pages

- The "Share" button opens the share modal: enter an optional title, choose a validity period (never / 1 / 7 / 30 / 90 / 365 days) and generate a read-only `…/s/<token>` link plus a QR code (SVG).
- The share card shows title, version, status (active / expired / revoked), view count, link, copy link, copy token, open share page, toggle QR code and revoke.
- The public share page needs **no login** and shows a 3D preview, KPIs, file downloads (STL / 3MF / STEP / PDF / DXF / SVG / BOM / ZIP) and view count — **never the script source**, other projects or user information.
- Revoking invalidates the link immediately; expired links stop working automatically.
- QR codes are generated server-side (`GET /api/public/share/{token}/qr.svg?origin=…`) for printing or embedding in review documents.

![Share modal with QR code](docs/images/share.png)

![Public read-only share page](docs/images/share-page.png)

### 19. API tokens and activity log

- **API tokens**: create from "API Token" on the dashboard; the plaintext is shown only once. Use `Authorization: Bearer <token>` with any API — handy for scripts, CI or third-party integration. Revoke from the same place (`GET/POST/DELETE /api/tokens`).
- **Activity log**: the dashboard "Activity log" lists logins, project creation, version generation, sharing, deletion and more (`GET /api/activity?limit=&kind=&project_id=`).

### 20. Project backup, export and import

- Export: "Export backup" produces a `.cadforge.json` file (`format: cadforge-project`, `version: 1`) containing project info and **all historical versions** (scripts, parameters, notes).
- Import: dashboard "Import backup" restores the project and history on a new instance from a `.cadforge.json` file (`POST /api/projects/import`) — for migrations or archiving.

### 21. Batch generation

- `POST /api/projects/batch` creates/generates several projects in one call (or the same template with different parameters) and returns the result of each item — useful for batch output or configuration comparison.

### 22. Command palette, themes and mobile

- **Command palette**: `Ctrl + K` (macOS `⌘ + K`) to jump between pages, run actions, switch themes and search/open projects.
- **Themes**: 4 built-in themes switchable from the top bar and remembered: Aurora (default deep-space aurora), Quantum teal, Cyber purple-magenta, Holo blue.
- **UI language (multi-language dropdown)**: a globe-icon dropdown on the login page and in the top bar (workspace title bar) lists each language by its native name (e.g. English, 简体中文) and is extensible (register new languages in `LANGUAGES` in `i18n.ts`; untranslated text falls back to English); all interface text, hints and error messages refresh immediately without reloading. The choice is stored in `localStorage` (key `owl_lang`); on first visit the UI defaults to English (switch to Chinese manually; the choice is remembered), and `html[lang]` is kept in sync.
- **Mobile**: below 720px the top bar is simplified and cards are single-column; the workspace switches between "3D model / AI chat / Versions / Specs" segments and the 3D toolbar moves to the bottom; below 640px modals go fullscreen with safe-area support.
- **PWA**: installable to the home screen (standalone). The Service Worker only precaches the app shell (`/index.html`, entry JS, icons, manifest), **never intercepts `/api/` and caches no API or user data**; the shell opens offline and updates automatically when online.

![Command palette](docs/images/command-palette.png)

| Mobile dashboard | Mobile workspace | Mobile face pick | Mobile cylinder pick |
|---|---|---|---|
| ![Mobile dashboard](docs/images/mobile-dashboard.png) | ![Mobile workspace](docs/images/mobile-workspace.png) | ![Mobile face pick](docs/images/mobile-pick-plane.png) | ![Mobile cylinder pick](docs/images/mobile-pick-cyl.png) |

### 23. Engineering calculators

The top-bar "Calc" entry opens the design-check page (`/calc`) — pure backend formulas driving a reactive form, no AI required, works offline. The left sidebar lists 6 calculators by group with search; the right side recalculates on blur/Enter and shows a verdict (pass / attention / fail), key results, calculation steps and notes, plus a "Reset defaults" button.

| key | Name | Group | Main inputs | Main outputs |
|---|---|---|---|---|
| `bearing_life` | Rolling bearing life | Transmission | Basic dynamic load rating C, equivalent load P, speed n, bearing type (ball / roller), required life | Life exponent ε, L10 (million rev), L10h (hours) and verdict |
| `bolt_torque` | Bolt preload / tightening torque | Fasteners | Size M3–M30, property class 4.8–12.9, preload utilization φ, torque factor K | Preload, tightening torque, tensile stress and utilization |
| `shaft_torsion` | Shaft torsion strength / stiffness | Transmission | Power, speed, outer/inner diameter (solid / hollow), length, material, allowable twist | Torque, shear stress, twist per unit length, total twist, safety factor |
| `gear_check` | Spur gear simplified check | Transmission | Module, tooth counts, face width, torque, application factor, material, required safety factors | Tooth-root bending and contact stress / safety factors |
| `spring_check` | Helical compression spring | Elastic elements | Wire diameter, mean diameter, active coils, load, material | Spring index, rate, deflection, max shear stress (Wahl factor), solid height |
| `beam_deflection` | Beam bending / deflection | Structures | Support and load type (simply supported / cantilever × point / uniform), span, section, elastic modulus, allowable stress and deflection | Max moment, bending stress, max deflection and verdict |

- API: `GET /api/calc` lists calculators and input specs; `POST /api/calc/{key}` with `{"inputs": {"C": 30500, ...}}` returns `summary`, `verdict` (`ok` / `warn` / `bad`), `steps`, `notes` and `disclaimer`. Inputs are sanitized and clamped server-side.
- A disclaimer at the bottom states that results are simplified engineering estimates for concept selection; formal design must follow standards, FEA and supplier data.

### 24. Importing external models (STEP/STL)

The dashboard "Import model" button imports an external CAD file as a new project (`POST /api/projects/import-model`):

| Format | Extensions | Notes |
|---|---|---|
| STEP | `.step` / `.stp` | Read in the sandbox with build123d `import_step`; STL, drawings and volume / bounding box / surface area metrics are generated automatically. View, analyze, export, or ask the AI to rebuild a parametric model from it |
| STL | `.stl` | Stored directly as the model file; triangle count, volume, bounding box, surface area and min corner are parsed. View, analyze, draw and export; no parametric features |

- Limits: single file ≤ 40 MB (also checked client-side), STL bounding box max edge ≤ `MAX_DIM_MM` (default 2000 mm), length limits on file name and fields.
- You can set the project name, category and a note; after import the workspace opens with version source `import` and an `import` entry in the activity log.
- **Reverse proxy note**: the body is a Base64-encoded file, so Nginx needs `client_max_body_size` of at least `60m` (the example config uses `64m`).

### 25. Webhook notifications

The dashboard "Webhook" button opens the management modal. Whenever an activity log entry is created (project created, version generated, share created, template pack exported, …) Owl-cad POSTs the event asynchronously to your URL — ready for chat bots, n8n, Zapier or your own service.

- Fields: URL (`http://` or `https://`), event filter (`*` for all, or comma-separated kinds such as `create,run,share`), optional signing secret, enabled flag.
- Delivery: `POST`, `Content-Type: application/json`, headers `X-OwlCAD-Event: activity` and (when a secret is set) `X-OwlCAD-Signature: sha256=<HMAC-SHA256 hex>` computed over the raw body. Body:

```json
{"event": "activity", "kind": "create", "text": "Created project: …", "project_id": "…", "timestamp": "2026-01-01T00:00:00+00:00"}
```

- Delivery times out after 5 seconds and failures are only logged; events with `kind == "webhook"` (adding/removing a webhook itself) are never delivered, avoiding loops.
- API: `GET /api/webhooks`, `POST /api/webhooks`, `DELETE /api/webhooks/{wid}`, `POST /api/webhooks/{wid}/test` (sends a test message immediately and returns the HTTP status).

Signature verification example (Python):

```python
import hashlib, hmac
expected = "sha256=" + hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
assert hmac.compare_digest(expected, request.headers.get("X-OwlCAD-Signature", ""))
```

### 26. MCP Server integration

`mcp_server.py` in the repository root is a **Model Context Protocol (MCP)** server written with the Python standard library only. It speaks stdio and exposes Owl-cad modeling, calculators, analysis, quotation and export to MCP-compatible AI clients (Claude Desktop, Claude Code or any other MCP client).

- Auth: create an **API token** in the Owl-cad dashboard and pass it via `OWLCAD_TOKEN`; alternatively use `OWLCAD_USERNAME` / `OWLCAD_PASSWORD` (default `admin` / `admin123`), re-logging in automatically when the token expires (credentials mode only). The HTTP client bypasses system proxies; set `OWLCAD_INSECURE=1` for self-signed certificates.
- 52 tools in total. Base 14: `list_templates`, `build_template`, `create_project_from_template`, `list_projects`, `get_project`, `get_project_params`, `update_project_params`, `run_project_code`, `get_analysis`, `get_quote`, `export_file`, `list_calculators`, `run_calculator`, `import_model`; `export_file` supports `stl` / `step` / `dxf` / `flat_svg` / `drawing_pdf` / `drawing_svg` / `drawing_dxf` / `3mf` / `glb` / `gltf` / `usdz` / `obj` / `bom` / `quote_csv` / `quote_pdf` / `package`.
- Advanced editing (v1.3) 16: `get_features`, `edit_feature`, `insert_feature`, `reorder_feature`, `pick_operation`, `direct_op`, `preview_code`, `apply_code`, `list_variables`, `set_variable`, `list_configs`, `compare_configs`, `apply_config`, `mesh_analyze`, `mesh_process`, `list_branches`.
- Manufacturing & process (v1.5) 22: `dfm_mold_analysis`, `print_orientation`, `print_slice`, `nest_layout`, `cam_toolpath`, `list_stdparts`, `build_stdpart`, `tolerance_stack`, `fea_materials`, `fea_static`, `topology_optimize`, `lattice_fill`, `ecad_parse`, `ecad_analyze`, `import_2d_sketch`, `image_to_model`, `drawing_adv`, `motion_simulate`, `collab_members`, `sheet_forming_check`, `sheet_unfold`, `design_agent`.
- Both newline-delimited JSON and `Content-Length` framing are supported; protocol version `2024-11-05`.

Client configuration example (Claude Desktop `claude_desktop_config.json`, or any client with `mcpServers`):

```json
{
  "mcpServers": {
    "owl-cad": {
      "command": "python",
      "args": ["/path/to/owl-cad/mcp_server.py"],
      "env": {
        "OWLCAD_BASE": "http://127.0.0.1:3402",
        "OWLCAD_TOKEN": "<API token created in Owl-cad>"
      }
    }
  }
}
```

Or with the Claude Code CLI:

```bash
claude mcp add owl-cad -e OWLCAD_BASE=https://<host>:3402 -e OWLCAD_TOKEN=<token> \
  -- python /path/to/owl-cad/mcp_server.py
```

Self-test: `python mcp_server.py --selftest` (lists tools and calls `list_projects`). The MCP server stores no secrets; the token is read from the environment only.

---

### 27. Advanced editing studio (v1.3)

The **Edit** button in the workspace top bar opens the **Advanced Editing Studio** as a floating panel docked on the left of the 3D viewport, like the feature tree (it no longer covers the screen; drag its right edge to resize, click the collapse button to fold it into a small "Advanced edit" tag, Esc to close), while the 3D view on the right stays freely orbitable. v1.3 provides the twelve tabs below (the fifteen v1.5 process tabs are described in section 28); all of them share one "preview first, apply later" workflow: pressing **Preview** shows the change directly in the main 3D view in real time (the panel footer lists preview dimensions / volume / mass with **Apply as new version / Cancel preview**), and nothing changes until you press **Apply**, which creates a new version. Closing the panel discards unapplied previews. The right-hand chat / versions / parameters / analysis / spec pane can also be collapsed to the right into a slim rail and expanded again at any time, giving more room to the 3D view.

| Tab | Capability | Main endpoints |
|---|---|---|
| Features | Edit feature parameters directly, suppress / unsuppress, reorder, roll back to any feature, insert a new feature at any position | `GET /features`, `POST /features/edit\|insert\|reorder\|rollback` |
| Variables | Edit top-level dimension variables of the script (e.g. `L = 120`) and rebuild with every reference updated | `GET/POST /variables` |
| Direct edit (UG-style) | On a face/edge picked in 3D or with manually entered parameters: fillet, symmetric/asymmetric chamfer, delete blend (restore a sharp corner from a fillet/chamfer face), resize blend (change fillet radius or chamfer offsets), simple/counterbore/countersink/threaded/tapered holes (blind or through), shell (inward keeping the outer shape or outward thickening; top/bottom/both/closed/opened at the picked face), push/pull, offset region (push-pull a planar face or change the radius of a full cylindrical hole/boss), rotate face (tilt a planar face about a coordinate axis through the picked point), delete face (auto-heal: remove through/blind holes, bosses, fillets and chamfers and patch the neighbours), draft (picked face or all side faces, selectable pull direction and neutral plane), replace face, mirror (keep or drop the original), pattern face (pick a full cylindrical hole or boss and copy it linearly, circularly or by mirror), split/trim body, scale, offset/thicken body, move, rotate, rib, linear/circular pattern, simplify body (batch-remove small holes, bosses and fillets/chamfers up to a diameter/radius threshold), move face (push-pull a planar face or translate a full cylindrical hole/boss), move edge (translate a straight edge along the normal components of its two adjacent planar faces), offset edge (offset a straight edge along the bisector of the two face normals), variable-radius fillet (blend from r1 to r2 along an edge), blend faces (pick two adjacent faces and fillet their shared edge), copy face / paste (translate the picked planar face, thicken it and add or cut material), thicken face (thicken any picked face — planar, cylindrical, hole wall, fillet or other curved surface — along its normal into a solid and add or cut material; a positive depth goes along the outward normal, shrinking holes on internal walls, a negative depth presses in or thins the body), sheet flange (bend a flange of a given angle from a plate edge), loft between faces (pick two planar section faces and loft a smooth or ruled transition between their outlines, adding or cutting material, optionally bridging two separate bodies), sweep along edge (pick a planar profile face and a model edge to sweep an extrusion along it, automatically following tangent-continuous edge chains, arcs and closed rings, with an optional end scale and add/cut), boolean box/cylinder/cone (add, subtract or intersect), explode, merge, clean coplanar faces; unsupported picks (e.g. a hole on a curved face) return a clear message | `POST /pick-op`, `POST /direct-op` |
| Configurations | Store multiple variable configurations, apply one to build, compare two configurations, rebuild all in batch, export CSV | `GET/POST/PATCH/DELETE /configs`, `/configs/{cid}/apply\|compare`, `/configs/rebuild-all`, `/configs/export.csv` |
| Sketch (UG-style modeling) | Click "草图建模" in the workspace or open the Sketch page in the studio: polyline / rectangle / circle / arc / slot / regular polygon / point, snapping to existing points and the origin, wheel zoom, middle-button pan, undo/redo, live dimensions, automatic horizontal/vertical/width/height/radius constraints plus horizontal, vertical, coincident, parallel, tangent, equal, concentric and angle constraints; select a sketch plane XY/XZ/YZ with offset. Extrude supports one/reverse/both directions, taper and boolean add/cut/intersect; revolve maps its axis to the chosen plane; sweep supports line/helix/circle paths and custom guide paths drawn as polylines and arcs in a guide canvas, plus multi-section sweeps (the main sketch sits at the path start and extra sections are positioned along the guide at t∈(0,1], automatically aligned to the tangent, giving scaling/transition along the path; circles inside a closed wireframe or concentric/nested circles are treated as inner holes for hollow sections); loft blends a main sketch with one or more extra sections (each extra section can be edited separately, copied from the main sketch and given its own plane offset; nested pure circles are also detected as a hollow ring section, and holed sections must share the same hole count), with smooth or ruled transition and boolean add/cut/intersect | `GET/PUT /sketch`, `POST /sketch/solve\|build`, `POST /sketch/project` (project an existing face into a sketch) |
| Assembly | Combine parts from multiple projects: axis mates (align / distance) and face-level mates — coaxial/concentric (cylindrical holes and bosses), tangent (cylinder-cylinder, cylinder-plane, plane-cylinder), flush/coplanar (plane-plane); full cylindrical and planar features (holes, bosses, planes) are extracted from the STEP file when the assembly is saved or mates are solved, and rotations/translations are solved from those features; silent interference checks, assembly STL preview and exploded views | `GET/PUT /assembly`, `/assembly/mates/apply\|explode\|preview`, `preview.stl` |
| Sheet metal | Edit the bend table and compute the flat pattern: bend angle, inside radius and K-factor → bend allowance BA / bend deduction BD, flat length, minimum hole-to-bend distance check, CSV export | `GET/PUT /sheet`, `POST /sheet/calc`, `GET /sheet/export.csv` |
| Mesh | Mesh health analysis (manifold / boundary edges / non-manifold edges / shell count / bounding box / volume / area), wall-thickness estimate, overhang detection, plus offline repair (fill holes / dedupe), decimation and normal unification; download the processed STL | `GET /mesh/analyze`, `POST /mesh/process`, `GET /mesh/file/{token}.stl` |
| Collaboration | Lightweight version collaboration: create branches, commit on a branch, check out, merge (with conflict reporting) and delete; line- or scope-based comments; project snapshots and restore | `GET/POST /branches`, `/branches/{bid}/commit\|checkout\|merge`, `GET/POST /comments`, `GET/POST /snapshots` |
| Drawing | Hand-edit the auto-generated 2D drawing: title block, technical notes, scale, material and dimension labels (add / remove / move / retype), then re-export SVG / DXF / PDF | `GET/PUT /drawing` |
| AI preview | Ask AI to rewrite the script from natural language, dry-run it in the sandbox and preview the resulting model; apply as a new version only when satisfied; failures are fed back to the AI for self-correction | `POST /ai/preview`, `POST /code/preview\|apply`, `GET /previews/{token}/model.stl\|step` |
| Appearance | Live-tune material, colour, metalness, roughness, opacity and process with immediate 3D preview; save to the project so it is restored on reopen (PBR-inspired shader) | `GET/PUT /appearance` |

Notes:

- Preview models (`/previews/{token}/…`) and mesh processing outputs (`/mesh/file/{token}.stl`) use one-time tokens validated against project ownership, so paths cannot be guessed.
- After picking a face or edge in 3D, a quick-action bar appears in the top-right of the viewport: edge → fillet / chamfer / variable fillet / move edge / offset edge / sheet flange / sweep along edge; planar face → hole / push-pull / tilt / replace face / mirror / copy face / loft; any face → offset region / thicken face / delete face / shell / move face / blend faces (cylindrical faces also offer pattern face; cylinder fillet faces and planar chamfer faces also offer delete blend / resize blend), plus draft on vertical side faces and curved faces (cylinder/cone); and direct edit / Ask AI. "Ask AI" attaches the picked element's type, labels and centre coordinates to the chat request as context (the `context` and `selected` fields of `/chat`).
- Every script-producing action (AI preview, sketch extrude, assembly, direct edit, …) still runs through the same restricted worker sandbox: no writes outside the working directory, no network access, no child processes.

---

### 28. Manufacturing and engineering extension suite (v1.5)

v1.5 adds **15 tabs** to the Advanced Editing Studio (27 tabs in total on the left) and extends the chain from design to manufacturability, simulation, drawings, export and team collaboration. Every tab that produces a model follows the same rule: preview first, then apply as a new version, leaving the original version untouched; all new capabilities are also exposed as MCP tools.

| Tab | Capability | Main endpoints |
|---|---|---|
| Mold DFM | Manufacturability checks for injection-molded parts: min/max wall thickness, draft angle and undercuts, deep cavities, fillets, rib thickness, boss design, ejection stroke and more, returning a score, risks and suggestions | `POST /dfm/mold` |
| 3D printing | Enumerates candidate build orientations, estimates support volume, contact area, overhang and height, suggests the best orientation and applies it as a new version in one click; detects local slicers (Cura / PrusaSlicer / OrcaSlicer / Bambu Studio, …) for slicing estimates | `GET /print3d/slicers`, `POST /print3d/analyze\|slice` |
| Nesting / CAM | Automatic 2D part nesting (rotation, spacing, margin, quantity per part, multiple sheets, utilization stats, SVG preview and nested DXF); followed by layered 2D milling toolpaths with GRBL / LinuxCNC / Marlin post-processors outputting G-code and NC files | `POST /nest`, `GET /nest/{token}.svg\|.dxf`, `POST /cam`, `GET /cam/{token}.nc` |
| Standard parts | Parametric standard parts library, previewable and insertable as a new version: hex-head bolts (GB/T 5782), socket-head cap screws (GB/T 70.1), hex nuts (GB/T 6170), flat washers (GB/T 97.1), deep-groove ball bearings (GB/T 276), O-rings (GB/T 3452.1), dowel pins (GB/T 119.1), T-slot aluminum profiles (slot 6 / slot 8), NEMA stepper motors, spur gears | `GET/POST /stdparts` |
| Tolerance stack-up | Multi-dimension assembly tolerance analysis: nominal value, upper/lower deviation and distribution (normal / uniform / triangular) per dimension, with an optional closing-link target; reports worst-case (WC), root-sum-square (RSS) and Monte Carlo simulation (yield, PPM, Cp / Cpk, histogram, contribution per dimension) | `POST /tolerance` |
| Export | One-stop export list: STL / STEP / 3MF (colored) / GLB / glTF / USDZ / OBJ+MTL, flat DXF/SVG, drawings SVG/DXF/PDF/JSON, BOM CSV, quotation CSV/PDF (by material / process / infill / batch), full ZIP package | `GET /appearance`; `GET /versions/{v}/model.glb\|gltf\|usdz\|obj\|mtl\|model.3mf?colored=1`, `quote.*`, `package.zip` |
| Design agent | Autonomous design agent: given a natural-language goal (e.g. "make a 100×60×30 battery box, 2 mm wall, with screw bosses"), the agent loops "rewrite script → sandbox build → evaluate geometry/DFM/cost metrics → decide to continue or finish", showing each round's action, reply, metric changes and a colored script diff; apply as a new version after confirmation | `POST /agent` |
| FEA | Linear-elastic static analysis: tetrahedral meshing of the project solid, solving with selected fixed and loaded faces (face / direction / force / gravity), returning max displacement, max von Mises stress and location, safety factor, stress histogram, reaction force and verdict | `GET /fea/materials`, `POST /fea` |
| Topology / lattice | Topology optimization: iteratively removes low-efficiency material under a volume fraction and loads/constraints while keeping load paths (convergence history, solid element count and preview); lattice fill: replaces the solid with Gyroid / Diamond / Schwarz / Cubic porous lattices (cell size, wall thickness, max size) | `POST /topopt`, `POST /lattice` |
| ECAD fit | Parses KiCad `.kicad_pcb` (or loads a demo board) to extract board outline, mounting holes, connectors, component heights and keep-out zones; checks height / keep-out / cutout / standoff positions against enclosure cavity, safety clearance, standoffs and wall thickness, listing pass / warn / fail items, and exports board outline DXF and layout SVG | `GET /ecad`, `POST /ecad/parse\|demo\|analyze`, `GET /ecad/board.dxf\|board.svg` |
| 2D / image | 2D profile → 3D: paste or upload SVG (path / polygon / rect / circle / ellipse) or DXF (closed polylines / circles / arcs / splines), automatically detecting outer contours and holes and extruding into a solid; image to model: photo grayscale height relief, or thresholded Logo / text raised nameplate, optionally with AI image recognition to recommend parameters | `POST /import/2d`, `POST /image-to-model`, `POST /ai/image-to-model` |
| Advanced drawing | On top of automatic drawings: title block (drawing name / number / material / designer / company / date), first/third-angle projection, view selection, A—A section (exact outline + 45° hatching, positioned by ratio or coordinate in mm, custom normal supported), detail views, hole tables, geometric tolerances and technical notes, with live SVG preview and SVG / DXF / PDF export (`POST` returns `pdf_url`) | `GET/POST /drawing-adv`, `GET /drawing-adv.svg\|.dxf`, `GET /drawing-adv/preview/{token}.pdf` |
| Single-sheet section | Cuts the model exactly along X / Y / Z (or a custom normal) and outputs an A3 single-sheet section drawing (45° hatching, dimensions, section area, title block) as SVG / DXF / PDF; the 3D viewer also supports live clipping preview | `POST /section`, `GET /section.svg\|.dxf`, `GET /section/preview/{token}.svg\|.dxf\|.pdf` |
| Motion simulation | Motion simulation for assemblies: rotation / explode animations computed frame by frame with interference checks at the chosen interval, returning a frame timeline, collision table and GIF animation | `GET/POST /assembly/motion`, `GET /motion/{token}.gif` |
| Real-time collaboration | WebSocket room collaboration: online members with colors, live active-tab sync, chat (recent history kept), edit locks (only one editor per target at a time, with holder notification on contention), cursor sharing; automatic exponential-backoff reconnect with fallback to member polling, and clear messages on auth failure / room full | `WS /api/projects/{pid}/collab?token=`, `GET /collab/members` |
| Sheet-metal forming | Forming process checks: louvers (length/width/count/pitch/flange), bridges, PEM nuts/standoffs, countersinks/counterbores (including remaining thickness check), bend reliefs, hems; pass / warn per item with dimension suggestions; also unfolds the current project using the sheet thickness / material / inside bend radius set above (SVG preview + DXF download) | `POST /sheet/forming-calc`, `POST /sheet/unfold`, `GET /sheet/unfold.dxf\|.svg` |

Notes:

- Public share pages now include an **AR / 3D viewer**: on iOS, tap USDZ to enter AR; other devices can download GLB. The share file list provides both `model.glb` and `model.usdz`.
- 3D-print slicing, AI image recognition and the design agent rely on local software or an external LLM; everything else works fully offline when not configured.
- Real-time collaboration requires the `websockets` package on the server (already listed in `requirements.txt`) and a reverse proxy that forwards WebSocket upgrade headers (see the deployment example below).

---

## Interface tour

| Area | Contents |
|---|---|
| Top bar | Brand and version, Projects / Templates / Calc navigation, command palette (Ctrl K), theme switcher, language toggle (中 / EN), user menu (change password / sign out) |
| Dashboard | My projects, search, import backup, import model (STEP/STL), Webhooks, activity log, API tokens, create from template, new project |
| Template library | Category filter + "My templates" + export/import template pack (`.owlpack`) + new code template; template cards show parameter count and description |
| Calc page | 6 engineering calculators: group filter, dynamic form, verdict / results / steps / notes, reset defaults |
| Workspace · top | Project name, Edit (advanced editing studio), 2D drawing, DXF, section drawing, advanced drawing, flat pattern, STL, STEP, Script, Share, Compare, More, version switcher |
| Workspace · 3D | StlViewer: reset / wireframe / edges / annotations / auto-rotate / screenshot / fullscreen + preset views; operation hints at the bottom; picking a face/edge shows the quick-action bar (edge: fillet / chamfer / variable fillet / move edge / offset edge / sheet flange / sweep along edge; planar face: hole / push-pull / tilt / replace face / mirror / copy face / loft; face: offset region / thicken face / delete face / shell / move face / blend faces; cylindrical face: pattern face; fillet or chamfer face: delete blend / resize blend; side/curved face: draft; direct edit / Ask AI) in the top-right |
| Workspace · left | Floating feature tree (expand / collapse / collapse all / clear highlight / re-parse); legend: add / cut / modify / base·part |
| Workspace · right | Chat / Versions / Parameters / Analysis / Specs tabs |

---

## Quick start

Requirements: **Python 3.11+** (3.12 recommended), **Node.js 18+** and npm. `build123d` and its OCCT dependencies ship as wheels for mainstream Windows / Linux / macOS platforms.

### 1. Backend

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate    Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python run.py --port 8000          # listens on 127.0.0.1:8000 by default
```

On first start, SQLite database, JWT secret and file storage are created in `backend/data/`, and the default account `admin` / `admin123` is created.

### 2. Frontend dev (hot reload)

```bash
cd frontend
npm install
npm run dev                        # http://127.0.0.1:5173, /api proxied to 127.0.0.1:8000
```

### 3. Production build (served by the backend)

```bash
cd frontend
npm run build                      # output in frontend/dist
```

The backend auto-detects `frontend/dist` (or the directory given by `CADFORGE_STATIC`) and serves the full app at `http://127.0.0.1:8000/`.

### 4. Configure AI (optional)

```bash
cp backend/config.example.json backend/config.json
```

Edit `backend/config.json`:

```json
{
  "ai_api": {
    "url": "https://api.deepseek.com/v1/chat/completions",
    "model": "deepseek-chat",
    "api_key": "sk-your-key"
  }
}
```

`url` can be any OpenAI-compatible `/chat/completions` endpoint. It can also be overridden via `CADFORGE_AI_KEY` and `CADFORGE_AI_URL`; the model name is `ai_api.model`. **`config.json` holds secrets: keep it in .gitignore, never put it in any static directory or commit it.**

Without AI configured: templates, the Parameters panel, script editing, feature tree, picking, analysis, drawings, exports and sharing all work; AI chat and "AI generated" reports are unavailable (reports fall back to the local rule template automatically).

---

## Configuration and environment variables

| Variable | Default | Description |
|---|---|---|
| `CADFORGE_CONFIG` | `backend/config.json` | Config file path (contains the AI key; mode 600 recommended) |
| `CADFORGE_DATA_DIR` | `backend/data` | Data directory: `cadforge.db`, `files/<project>/v<N>/`, `jwt_secret.key` |
| `CADFORGE_STATIC` | auto-detected | Frontend build output (`frontend/dist` or `backend/web`) |
| `CADFORGE_HOST` / `CADFORGE_PORT` | `127.0.0.1` / `8000` | Listen address (or `run.py --host/--port`) |
| `CADFORGE_AI_KEY` / `CADFORGE_AI_URL` | — | Override the AI key / URL from the config file (model name via `ai_api.model`) |
| `CADFORGE_JWT_SECRET` | auto-generated | Generated on first start and saved in the data directory if unset |
| `CADFORGE_DEFAULT_USER` | `admin` | Default administrator name; created if missing, empty string disables it. Existing users are never reset |
| `CADFORGE_DEFAULT_PASSWORD` | `admin123` | Default administrator password (only used at auto-creation) |

Other built-in limits: script execution timeout 60 s (`WORKER_TIMEOUT`), max bounding-box edge 2000 mm (`MAX_DIM_MM`), one automatic retry on generation failure (`MAX_ATTEMPTS = 2`), AI call timeout 180 s (`AI_TIMEOUT`), JWT TTL 30 days.

---

## Modeling script model and sandbox

Scripts produced by the AI, templates or manual editing are **build123d parametric Python scripts** executed in an isolated subprocess:

```
python -I app/worker.py code.py out.stl workdir out.step out.dxf out.flat.svg out.drawing.json out.pick.bin
```

- **Libraries**: `build123d`, `cadlib` (enclosures, holes, bosses, slots, …), `sheetlib` (sheet-metal bends and unfolding), `mechlib` (gears, pulleys, flanges, stepped shafts, bearing blocks, …), `gb` (GB standard lookups) and computational modules such as `math`.
- **Output contract**: assign the final solid to `result` (one solid or a list); sheet-metal parts may additionally assign `flat` (the unfolded solid).
- **Sandbox**: the worker starts with `python -I` and installs an audit hook (`sys.addaudithook`):
  - no network access (`socket.connect/bind/sendto/getaddrinfo`, `urllib.Request`, …);
  - no subprocesses or process control (`subprocess.Popen`, `os.system`, `os.exec*`, `os.fork`, `os.kill`, …);
  - no reading or writing files outside the working directory;
  - imports restricted to an allowlist; builtins such as `open`, `eval`, `exec`, `compile`, `input`, `exit` are removed.
- **Main-process checks**: output volume > 0, bounding box ≤ 2000 mm, geometric validity and watertightness; failures are fed back to the AI for fixing.
- **Picking data**: the worker also writes `pick.bin` (`CFPK` format: `"CFPK" | u32 version | u32 metaLen | u32 nTri | u32 nEdgePts | meta JSON | Float32 positions | Uint32 triangle-face ids | Float32 edge points`) for frontend face/edge picking; limits: 8 MB, 6000 faces, 4000 edges.

> The sandbox prevents accidental misuse of system resources by generated scripts; it is not a hardened boundary against malicious code. Do not open registration to untrusted users or expose the service on untrusted networks.

---

## Project structure

```
cadforge/
├── backend/                       # FastAPI backend
│   ├── run.py                     # entry point: python run.py [--host] [--port]
│   ├── requirements.txt           # pinned dependencies
│   ├── config.example.json        # config sample (copy to config.json, never commit)
│   └── app/
│       ├── main.py                # FastAPI entry, /api/health, SPA static serving
│       ├── config.py              # paths / AI config / JWT secret / limits
│       ├── database.py models.py security.py schemas.py service.py
│       ├── categories.py          # 5 modeling categories
│       ├── prompts.py llm.py      # prompts and LLM calls (OpenAI-compatible)
│       ├── generation.py          # chat modeling / concept mode / confirm / auto-fix
│       ├── templates.py           # 40 built-in parametric templates
│       ├── utemplates.py          # my templates / code templates
│       ├── calc.py                # 6 engineering design calculators (bearing/bolt/shaft/gear/spring/beam)
│       ├── webhooks.py            # async webhook delivery with HMAC signing
│       ├── params.py              # top-level numeric constants → parameters
│       ├── worker.py              # sandboxed subprocess: run script and export
│       ├── runner.py              # main-process worker runner and validation
│       ├── cadlib.py              # plastic / general modeling helpers
│       ├── sheetlib.py            # sheet-metal bends, unfolding, DXF/SVG flat patterns
│       ├── mechlib.py             # mechanical part modeling
│       ├── gb.py                  # GB standard tables
│       ├── materials.py           # 19 materials, 6 processes, cost & DFM estimates
│       ├── drawing.py             # 2D drawing SVG rendering
│       ├── drawing_dxf.py         # 2D drawing DXF (ezdxf, R2010)
│       ├── exports.py threemf.py  # 3MF, PDF, BOM, quotation (CSV/PDF), ZIP exports
│       ├── tracer.py              # feature tree tracing and highlight rendering
│       ├── script_edit.py         # v1.3: feature locate / parameter rewrite / reorder / insert / rollback
│       ├── sketch_solver.py       # v1.3: constrained sketch solver and extrude / revolve / sweep / loft
│       ├── assembly.py            # v1.3: project part assembly, mates and interference checks
│       ├── sheet_adv.py           # v1.3: sheet-metal bend table and flat-pattern calculation
│       ├── mesh_adv.py            # v1.3: mesh analysis, wall-thickness / overhang checks, repair and decimation
│       ├── dfm_mold.py            # v1.5: injection-molding DFM (wall / draft / undercut / deep cavity / ribs / bosses / ejection)
│       ├── print3d.py             # v1.5: 3D-print orientation scoring and slicer integration
│       ├── nest_cam.py            # v1.5: 2D nesting and 2.5D milling toolpaths / G-code post-processors
│       ├── stdparts.py            # v1.5: standard parts (fasteners / bearings / O-rings / pins / profiles / steppers / gears)
│       ├── tolerance.py           # v1.5: tolerance stack-up (worst case / RSS / Monte Carlo / Cp·Cpk / contribution)
│       ├── agent.py               # v1.5: autonomous design agent (rewrite-build-evaluate loop)
│       ├── fea.py topopt.py       # v1.5: linear-elastic FEA; topology optimization and lattice infill
│       ├── ecad.py                # v1.5: KiCad PCB parsing and board-to-enclosure fit checks
│       ├── import2d.py            # v1.5: SVG/DXF profile extrusion; image-to-relief / nameplate
│       ├── drawing_adv.py         # v1.5: advanced drawings (title block / sections / detail views / hole table / GD&T)
│       ├── motion.py              # v1.5: assembly motion simulation and GIF output
│       ├── collab_ws.py           # v1.5: WebSocket real-time collaboration rooms and member polling endpoint
│       ├── mesh_formats.py        # v1.5: GLB / glTF / USDZ / OBJ+MTL and colored 3MF export
│       ├── vendor/segno/          # bundled QR code library (BSD-3-Clause)
│       └── routers/               # auth projects generate files templates extra calc advanced craft
├── frontend/                      # Vue 3 + TypeScript frontend
│   ├── index.html package.json package-lock.json vite.config.ts tsconfig.json
│   ├── public/                    # manifest.webmanifest, sw.js, icons/
│   ├── scripts/gen_icons.py       # generates PWA / Apple Touch icons
│   ├── src/
│   │   ├── api.ts router.ts stores/auth.ts toast.ts themes.ts md.ts styles.css
│   │   ├── views/                 # Login / Dashboard / Templates / Workspace / Share / Calc
│   │   └── components/            # StlViewer ChatPanel ConceptCard VersionPanel
│   │                              # FeatureTreePanel ParamPanel AnalysisPanel
│   │                              # CompareModal ShareModal CommandPalette TopBar ...
│   │       └── studio/            # Advanced Editing Studio: EditStudioModal + 27 panels + SketchCanvas
│   │                              # v1.5 additions: DfmPanel PrintPanel NestPanel StdPartsPanel TolPanel ExportPanel AgentPanel
│   │                              #   FeaPanel TopoptPanel EcadPanel Import2dPanel DrawingAdvPanel MotionPanel
│   │                              #   RealtimePanel FormingPanel + craftUtil.ts
│   └── dist/                      # npm run build output (not committed)
├── mcp_server.py                  # MCP stdio server (52 tools, standard library only)
├── tests/                         # automated tests: smoke / remote_check / v11_check / v12_check / v13_check / v15_check / mcp_check / ui_check / v11_ui_check / mobile_check
├── examples/                      # example model scripts
│   ├── remote/                    # handheld remote control: back shell / front / keypad / battery door + assembly
│   ├── camera/                    # bullet camera: body / front cover / sunshield / wall bracket + assembly
│   ├── make_assembly.py           # merges part scripts into 00_assembly.py (full assembly)
│   ├── run_demo.py                # runs all examples locally in the sandbox, writes examples/_out/
│   └── publish_demo.py            # publishes examples to a running instance (my templates + demo projects)
├── docs/                          # documentation assets
│   ├── images/                    # screenshots (23)
│   └── animations/                # feature demo GIFs (3)
├── .gitignore
├── LICENSE
└── README.md / README.en.md
```

---

## HTTP API overview

All endpoints are prefixed with `/api`. Except for `/api/health`, `/api/categories`, `/api/meta`, register/login and the public share endpoints, every call needs `Authorization: Bearer <JWT or API token>`. File endpoints are also authenticated and check resource ownership.

| Module | Method and path | Description |
|---|---|---|
| System | `GET /api/health` | `{ok, app, version, ai_configured}` |
| | `GET /api/categories` / `GET /api/meta` | Categories, materials and process metadata |
| Auth | `POST /api/auth/register` `POST /api/auth/login` `GET /api/auth/me` `POST /api/auth/change-password` | Register, login, current user, change password |
| Projects | `GET/POST /api/projects` `GET/PATCH/DELETE /api/projects/{pid}` | List, create, detail, rename, delete |
| | `POST /api/projects/from-template` | Create a project from a built-in/user template and build v1 |
| | `POST /api/projects/{pid}/run` `POST /api/projects/{pid}/restore` | Run script to create a new version; restore a version |
| | `POST /api/projects/batch` | Batch generation |
| | `GET /api/projects/{pid}/export` `POST /api/projects/import` | Project backup export / import |
| | `POST /api/projects/import-model` | Import a STEP / STL model as a new project (Base64, ≤ 40 MB) |
| Generation | `POST /api/projects/{pid}/chat` | AI chat modeling (or concept mode) |
| | `POST /api/projects/{pid}/concepts/{cid}/confirm` | Confirm a concept to build the final model |
| Templates | `GET /api/templates` `GET /api/templates/{tid}` `POST /api/templates/{tid}/build` | Built-in template list, detail, build with parameters |
| My templates | `GET/POST /api/user-templates` `DELETE /api/user-templates/{tid}` | User template CRUD |
| | `GET /api/user-templates/export?download=1` `POST /api/user-templates/import` | Export / import `.owlpack` template packs (`overwrite` optional) |
| | `POST /api/projects/{pid}/save-template` | Save the current project version as a user template |
| Calculators | `GET /api/calc` `POST /api/calc/{key}` | Calculator list; run a design calculation |
| | `GET /api/projects/{pid}/versions/{v}/quote.csv` `…/quote.pdf` | Quotation CSV / PDF (`material` `process` `infill` `batch` query params) |
| Parameters / features | `GET/POST /api/projects/{pid}/params` | Parse parameters; rebuild from submitted parameters |
| | `GET /api/projects/{pid}/versions/{v}/tree` | Feature tree |
| | `GET /api/projects/{pid}/versions/{v}/tree/hl/{sid}.stl` | Highlight STL for a feature |
| | `GET /api/projects/{pid}/versions/{v}/pick.bin` | Face/edge picking data |
| Analysis | `GET /api/materials` | Material and process library |
| | `GET /api/projects/{pid}/analysis` | DFM, cost, mass, time, score |
| | `POST /api/projects/{pid}/review` `POST /api/projects/{pid}/process-doc` | Review report / process sheet (Markdown) |
| Compare | `GET /api/projects/{pid}/compare` | Version metrics, features and script diff |
| Files | `GET /api/projects/{pid}/versions/{v}/{name}` | `model.stl` `model.step` `flat.dxf` `flat.svg` `drawing.json` `drawing.svg` `drawing.dxf` `model.3mf` (`?colored=1&color=`) `model.glb` `model.gltf` `model.usdz` `model.obj` `model.mtl` `drawing.pdf` `bom.csv` `quote.csv` `quote.pdf` `package.zip` |
| | `GET /api/projects/{pid}/concepts/{cid}/model.stl` | Concept preview model |
| Shares | `POST/GET /api/projects/{pid}/shares` `DELETE /api/projects/{pid}/shares/{sid}` `DELETE /api/shares/{sid}` | Create, list, revoke shares |
| | `GET /api/public/share/{token}` `…/qr.svg?origin=` `…/{name}` | Public info, QR code, file download |
| Integration | `GET/POST /api/tokens` `DELETE /api/tokens/{tid}` | API token management |
| | `GET /api/activity?limit=&kind=&project_id=` | Activity log |
| | `GET/POST /api/webhooks` `DELETE /api/webhooks/{wid}` `POST /api/webhooks/{wid}/test` | Webhook management, deletion and test delivery |
| Advanced edit | `GET /api/projects/{pid}/features` `POST …/features/edit\|insert\|reorder\|rollback` | Direct feature parameter edits, suppress/unsuppress, reorder, rollback, insert |
| | `GET/POST /api/projects/{pid}/variables` | Dimension variable read / update |
| | `POST /api/projects/{pid}/pick-op` `POST …/direct-op` | Face/edge pick operations (fillet / asymmetric chamfer / delete & resize blend / delete face (auto-heal) / hole (counterbore/countersink/thread/tapered) / shell (inward/outward) / push-pull / offset region / rotate face (tilt) / draft / replace face / mirror / pattern face (linear/circular/mirror) / split / trim / scale / offset / move / rotate / rib / simplify body / move face / move edge / offset edge / variable fillet / blend faces / copy face / thicken face / sheet flange / loft between faces / sweep along edge / clean / boolean (add/subtract/intersect, box/cylinder/cone)) |
| | `GET/POST/PATCH/DELETE /api/projects/{pid}/configs…` `POST …/configs/compare` `…/rebuild-all` `GET …/configs/export.csv` | Configuration table management and batch rebuild |
| | `GET/PUT /api/projects/{pid}/sketch` `POST …/sketch/solve\|build` `GET /api/sketch/default` `POST /api/sketch/project` | Constrained sketch save, solve, solid generation and face projection |
| | `GET/PUT /api/projects/{pid}/assembly` `POST …/assembly/mates/apply\|explode\|preview` `GET …/assembly/preview.stl` | Assembly, mates (align / distance / coaxial / tangent / flush), feature extraction, interference, explode and preview |
| | `GET/PUT /api/projects/{pid}/sheet` `POST …/sheet/calc` `GET …/sheet/export.csv` | Sheet-metal bend table, flat-pattern calculation and export |
| | `GET /api/projects/{pid}/mesh/analyze` `POST …/mesh/process` `GET …/mesh/file/{token}.stl` | Mesh analysis, repair/decimation and download |
| | `GET/POST /api/projects/{pid}/branches` `POST …/branches/{bid}/commit\|checkout\|merge` `DELETE …/branches/{bid}` | Branch create, commit, check out, merge, delete |
| | `GET/POST /api/projects/{pid}/comments` `PATCH/DELETE /api/comments/{cid}` | Review comments |
| | `GET/POST /api/projects/{pid}/snapshots` `POST …/snapshots/{sid}/restore` `DELETE …/snapshots/{sid}` | Snapshot save, restore and delete |
| | `GET/PUT /api/projects/{pid}/drawing` | 2D drawing title block, annotations and technical notes editing |
| | `POST /api/projects/{pid}/ai/preview` `POST …/code/preview\|apply` `GET …/previews/{token}/model.stl\|step` | AI change preview, script preview and apply |
| | `GET/PUT /api/projects/{pid}/appearance` | Material appearance read / save |
| Manufacturing (v1.5) | `POST /api/projects/{pid}/dfm/mold` | Injection-molding DFM analysis (score, wall thickness, draft, undercuts, deep cavities, ribs, bosses, ejection) |
| | `GET /api/projects/{pid}/print3d/slicers` `POST …/print3d/analyze\|slice` | Local slicer list; 3D-print best orientation analysis and slicing estimate |
| | `POST /api/projects/{pid}/nest` `GET …/nest/{token}.svg\|.dxf` | 2D nesting, preview and DXF download |
| | `POST /api/projects/{pid}/cam` `GET …/cam/{token}.nc` | Milling toolpath generation (G-code / NC download) |
| | `GET/POST /api/projects/{pid}/stdparts` | Standard part list and parametric build (`apply=true` inserts as a new version) |
| | `POST /api/projects/{pid}/tolerance` | Tolerance stack-up analysis (worst case / RSS / Monte Carlo) |
| | `POST /api/projects/{pid}/agent` | Autonomous design agent (`apply=false` returns preview and script, `apply=true` applies as a new version) |
| | `GET /api/projects/{pid}/fea/materials` `POST …/fea` `POST …/topopt` `POST …/lattice` | FEA materials and faces; static analysis; topology optimization; lattice fill |
| | `GET /api/projects/{pid}/ecad` `POST …/ecad/parse\|demo\|analyze` `GET …/ecad/board.dxf\|board.svg` | ECAD board fit: saved parameters, KiCad parse, demo board, fit analysis and board outline export |
| | `POST /api/projects/{pid}/import/2d` `POST …/image-to-model` `POST …/ai/image-to-model` | SVG/DXF profile extrusion; image to relief / nameplate; AI image parameter suggestion |
| | `GET/POST /api/projects/{pid}/drawing-adv` `GET …/drawing-adv.svg\|.dxf` | Advanced drawing configuration, generation, preview and download |
| | `POST /api/projects/{pid}/section` `GET …/section.svg\|.dxf` | Single-sheet section drawing (`axis` / `pos` / `frac` / `normal`) and direct download |
| | `GET /api/projects/{pid}/section/preview/{token}.svg\|.dxf\|.pdf` | Section drawing preview / download (SVG, DXF, A3 PDF) |
| | `GET/POST /api/projects/{pid}/assembly/motion` `GET …/motion/{token}.gif` | Assembly motion simulation (rotate / explode) and GIF download |
| | `WS /api/projects/{pid}/collab?token=&tab=` `GET …/collab/members` | WebSocket real-time collaboration; member polling fallback |
| | `POST /api/projects/{pid}/sheet/forming-calc` `POST …/sheet/unfold` `GET …/sheet/unfold.dxf\|.svg` | Sheet-metal forming checks; bend-table unfolding and download |

---

## Deployment guide

Owl-cad is a standard FastAPI app and runs anywhere Python runs. Recommended architecture:

```
Browser ──HTTPS──▶ Nginx ──┬─ /     → frontend static dir web/ (SPA fallback index.html)
                           └─ /api/ → uvicorn 127.0.0.1:8000 (read/write timeout 300s)
```

### Example: Linux + systemd + Nginx

```bash
# 1) Directories
sudo mkdir -p /opt/owlcad/{web,backend,data}
sudo useradd -r -s /usr/sbin/nologin owlcad

# 2) Code and virtualenv
sudo cp -r backend/* /opt/owlcad/backend/
python3 -m venv /opt/owlcad/venv
/opt/owlcad/venv/bin/pip install -r /opt/owlcad/backend/requirements.txt

# 3) Frontend build
cd frontend && npm ci && npm run build
sudo cp -r dist/* /opt/owlcad/web/

# 4) AI config (outside the static root, mode 600)
sudo cp backend/config.example.json /opt/owlcad/config.json
sudo chmod 600 /opt/owlcad/config.json      # then fill in your real api_key
sudo chown -R owlcad:owlcad /opt/owlcad
```

`/etc/systemd/system/owlcad.service`:

```ini
[Unit]
Description=Owl-cad
After=network.target

[Service]
User=owlcad
WorkingDirectory=/opt/owlcad/backend
Environment=CADFORGE_CONFIG=/opt/owlcad/config.json
Environment=CADFORGE_DATA_DIR=/opt/owlcad/data
Environment=CADFORGE_STATIC=/opt/owlcad/web
Environment=CADFORGE_JWT_SECRET=replace-with-a-long-random-string
# Create the admin account on first start (existing users are never reset)
Environment=CADFORGE_DEFAULT_USER=admin
Environment=CADFORGE_DEFAULT_PASSWORD=replace-with-a-strong-password
ExecStart=/opt/owlcad/venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
Restart=always

[Install]
WantedBy=multi-user.target
```

> With the working directory set to `backend/`, `ExecStart` can also be `/opt/owlcad/venv/bin/python run.py --port 8000`.

Nginx server snippet (`Upgrade` / `Connection` forward the real-time collaboration WebSocket; `websockets` is installed with `requirements.txt`):

```nginx
map $http_upgrade $connection_upgrade {
    default upgrade;
    ''      close;
}

server {
    listen 443 ssl;
    server_name cad.example.com;
    ssl_certificate     /etc/ssl/certs/cad.example.com.pem;
    ssl_certificate_key /etc/ssl/private/cad.example.com.key;

    root /opt/owlcad/web;
    index index.html;
    client_max_body_size 64m;

    location /api/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection $connection_upgrade;
        proxy_read_timeout 300s;
        proxy_send_timeout 300s;
    }

    location = /sw.js               { add_header Cache-Control "no-cache"; }
    location = /manifest.webmanifest { add_header Cache-Control "no-cache"; }
    location = /index.html          { add_header Cache-Control "no-cache"; }
    location /assets/               { add_header Cache-Control "public, max-age=31536000, immutable"; }
    location /icons/                { add_header Cache-Control "public, max-age=604800"; }

    location / { try_files $uri $uri/ /index.html; }
}
```

Then `sudo systemctl enable --now owlcad && sudo nginx -s reload`. Backups only need `/opt/owlcad/data/` and `/opt/owlcad/config.json`.

---

## Tests

```bash
# run from the repository root (the scripts locate backend/ automatically)
python tests/smoke.py                      # API smoke tests (fake LLM + temp data dir)
python tests/remote_check.py               # post-deploy self-check (no LLM calls)
python tests/v11_check.py                  # v1.1 API regression (shares, tokens, backup, analysis, …)
python tests/v12_check.py                  # v1.2 API regression (calculators, quotation, template packs, model import, webhooks, 40 templates)
python tests/v13_check.py                  # v1.3 advanced editing API regression (features, variables, direct edit, configs, sketch, assembly, sheet, mesh, branches, comments, snapshots, drawing, AI preview, appearance)
python tests/v15_check.py                  # v1.5 process extension API regression (mold DFM, 3D printing, nesting CAM, standard parts, tolerance stack-up, FEA, topology/lattice, ECAD, 2D/image import, advanced drawings, motion simulation, real-time collaboration, sheet-metal forming, agent, multi-format export and AR)
python tests/mcp_check.py                  # MCP Server end-to-end test (temp server + stdio driving all 52 tools)
python tests/ui_check.py http://127.0.0.1:8000            # Playwright end-to-end UI check (desktop 1600×1000)
python tests/ui_check.py http://127.0.0.1:8000 --chat     # same, plus a real AI chat call
python tests/v11_ui_check.py http://127.0.0.1:8000        # v1.1 UI checks
python tests/mobile_check.py http://127.0.0.1:8000        # mobile layout + PWA registration/cache/offline shell
```

Set `PYTHONIOENCODING=utf-8` if your console uses GBK. UI tests use Playwright with local Edge (`channel="msedge"`). Tests use temporary data directories and never touch production data.

---

## Example scripts

`examples/` contains two complete example sets, all executed by the same sandboxed runner used in production:

- `examples/remote/`: handheld remote control — back shell, front shell, keypad, battery door + assembly
- `examples/camera/`: indoor bullet camera — body, front cover, sunshield, wall bracket + assembly
- `examples/run_demo.py`: runs all parts locally and writes STL/STEP/drawings to `examples/_out/`
- `examples/make_assembly.py`: generates the assembly model scripts (`00_assembly.py`)
- `examples/publish_demo.py`: publishes example projects to a running Owl-cad instance; configure with `CF_BASE` (default `http://127.0.0.1:8000`), `CF_USER`, `CF_PASS`

```bash
python examples/run_demo.py
CF_BASE=http://127.0.0.1:8000 CF_USER=admin CF_PASS=admin123 python examples/publish_demo.py
```

---

## FAQ

**Q: Can I use it without AI?**
Yes. Templates, parameters, manual scripting, feature tree, picking, drawings, flat patterns, exports, analysis (local rule reports) and sharing do not depend on AI.

**Q: Which AI models are supported?**
Any model exposing an OpenAI Chat Completions-compatible endpoint; set `ai_api.url` and `model` in `config.json`. Prompts are written for Chinese engineering context, so Chinese-capable models usually perform better.

**Q: Why is the generated model the wrong size, or the script fails?**
Compilation/geometry errors are automatically fed back to the AI for one fix. If the result is still off, add explicit dimensions and structure in chat, edit the script directly, or start from a template and tune parameters.

**Q: Why is there no picking data?**
`pick.bin` is created at generation time and only exists for versions generated with v1.1 or later; very complex models above the limits (6000 faces / 4000 edges / 8 MB) may not provide picking.

**Q: Does a share link leak my script source?**
No. `GET /api/public/share/{token}` returns only title, version, KPIs and downloadable files, never script content. Revoking or expiry takes effect immediately.

**Q: Can an imported STEP / STL model be edited parametrically?**
STL is a triangle mesh with no parametric data — it can be viewed, analyzed, drawn and exported only. An imported STEP is converted to a solid with metrics and can be viewed, analyzed and exported, or the AI can rebuild a parametric script from its dimensions in chat. For true parametric editing, start from a template or let the AI model it.

**Q: Are calculator results good enough for formal design?**
The calculators use simplified engineering formulas for quick estimates and concept comparison. Formal design must follow national standards, FEA and supplier data.

**Q: How do I upgrade?**
Replace the code, re-run `pip install -r requirements.txt` and `npm run build`; keep `data/` and `config.json` untouched.

---

## Security recommendations

- Change the default password `admin123` right after first login; in production set a strong password via `CADFORGE_DEFAULT_PASSWORD`.
- `config.json` contains the AI API key: mode `600`, outside the static root, **never commit it, bundle it into frontend artifacts or share it**.
- `backend/data/` holds the database, model files and JWT secret — also keep it out of version control and public exposure; `.gitignore` already excludes it.
- Serve over HTTPS via a reverse proxy and bind the app to `127.0.0.1`.
- If you enable open registration, evaluate the sandbox boundary (see [Modeling script model and sandbox](#modeling-script-model-and-sandbox)); solo or small-team deployments should disable public registration or sit behind an intranet/VPN.
- Back up `data/` and `config.json` regularly; use "Export backup" for per-project archives.
- Webhooks only make outbound requests to URLs you configure — use trusted endpoints only; with a signing secret set, receivers should verify `X-OwlCAD-Signature`. The MCP Server reads its API token from environment variables only; never write it into config files or commit it.

---

## Third-party components

Owl-cad builds on these excellent open-source projects — thanks to their authors and communities:

- **Backend**: FastAPI, Uvicorn, SQLAlchemy, PyJWT, httpx, build123d / OpenCASCADE (OCCT), ezdxf, lib3mf, NumPy, SciPy, Matplotlib, Pillow, websockets (BSD-3-Clause, real-time collaboration), segno (BSD-3-Clause, bundled in `backend/app/vendor/segno`, see `LICENSE` there)
- **Frontend**: Vue 3, Vue Router, Pinia, Three.js, Vite, TypeScript
- **Standards referenced**: GB/T 6170, GB/T 70.1, GB/T 5782, GB/T 119.1, GB/T 1096, GB/T 276 fastener and bearing dimension tables

All components remain the property of their respective authors under their own open-source licenses.

---

## License

This project is released under the [MIT License](LICENSE), Copyright (c) 2026 Owl-cad contributors.
