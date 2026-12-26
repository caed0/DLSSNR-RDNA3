# Working on DLSSNR-AMD

Notes for contributors and coding assistants. README.md covers what the project is and how to build it.

## Layout rules

- `linux/` is the reference implementation. `windows/` is a separate copy for the AMD Windows driver
  and is changed on its own. The Windows package also uses the Linux RDNA 4 network build and model data.
- A workaround for the Windows driver goes into `windows/` only. A change goes into `linux/` only if
  it helps Linux. When a fix applies to both, make it in both, deliberately.
- Build scripts `cd` to the repository root themselves; run them from anywhere. Everything under
  `toolchain/`, `artifacts/` and `build/` is downloaded or generated and never committed.

## Things that must stay true

- **No NVIDIA files.** Never commit `nvngx_dlssnr.dll`, the weights, `CC_SILVER_AARDWOLD.bin`, `CC_SMALL_FP8.bin`, tensors extracted
  from the DLL, or packages that contain them. The installers extract models from the user's own DLL
  with `linux/package/model-tools/extract_model.sh` on Linux or `model-tools/dlssnr_extract_model.exe`
  in the Windows package. CI checks that packages carry no model.
- **Host and shaders agree.** For RDNA4, the C++ host is compiled with the defines in
  `*/build/arch/rdna4.sh` and the shaders with those in `*/shaders/rdna4/pipelines.json`. The RDNA3 Linux
  port pairs `linux/build/arch/rdna3.sh` with `linux/shaders/rdna3/pipelines.json`. In both cases,
  `shader-constants.txt` ties them together and the runtime refuses a shader folder that disagrees.
  Change both sides together.
- **Precision floor for the standard networks.** Keep at least the precision of NVIDIA's networks at every operation: FP8 only
  where the original uses FP8, FP16/FP32 elsewhere. No new lower-precision boundary, no truncated
  inputs or lookup tables. Changing the order of a reduction changes the picture too - it is not a free
  reordering.
  The RDNA4 OPTIMIZED networks use their own fitted weights and shader configurations. The RDNA3 Linux
  port keeps the earlier optimized networks, levels and optional int4 layers; its matched weight deltas
  live under `linux/data/CC_*_OPTIMIZED/rdna3`.
- **RenoDX's shaders stay RenoDX's.** `linux/shaders/renodx/` is RenoDX's code under its MIT licence; changes
  there are speed changes that leave every output bit as it was, each listed in the README in that folder.
- **Windows ACO Mode has a record for every network SPIR-V.** For RDNA 4, run
  `python3 linux/build/build_network.py rdna4` for the standard networks and again with
  `--network CC_SMALL_FP8_OPTIMIZED` and `--network CC_SILVER_AARDWOLD_OPTIMIZED` separately.
  Update `windows/data/aco/rdna4/records` for each changed SPIR-V hash. A new pipeline whose name
  has no native Windows shader needs a template alias in `shell-aliases.txt`.
  The RDNA 4 OPTIMIZED networks require ACO Mode on Windows and use their fitted weights and shader configurations;
  they no longer use int4 layers.
- **RDNA3 on Windows is ACO machine code only** (Linux: see the RDNA3 section below). RDNA3 and 3.5 retain
  their network levels and run from ACO machine code. Their network (CC_SMALL_FP8, CC_SMALL_FP8_OPTIMIZED at its three levels,
  CC_SILVER_AARDWOLD and CC_SILVER_AARDWOLD_OPTIMIZED with its int4 levels) runs from `windows/data/aco/rdna3/records`
  and `windows/data/aco/rdna3/int4/records` (one record per pipeline) and, in place of its SPIR-V, the package carries
  `windows/data/aco/rdna3/shaders` and `windows/data/aco/rdna3/<network level>/shaders`: each pipeline's interface shell
  naming its record (`OpModuleProcessed "nr-aco-record <hash>"`, `nr_pipeline_binary.hpp` `record_reference`) and the
  network's marker files. Its shader sources are `windows/shaders/rdna3`, with one overlay per network level.
  `windows/build/build_aco_network.py rdna3 [--network NAME] --out DIR` builds the SPIR-V the records were
  made from (a record's name is the FNV-1a 64 of that SPIR-V), and `windows/build/check_aco_network.py` checks a build
  against the stand-ins and the records. `windows/build/build_aco_records.py <gfx1201|phoenix> --spv DIR --out DIR
  [--windows-layout] [--compare DIR]` makes a build's records (RDNA4's from `linux/build/build_network.py rdna4`
  builds). Use `--compare` to check the generated records against the shipped ones. A source
  change needs new records, and records, stand-ins and markers change together.
- **RDNA3 Linux builds use their own shader overlays and fitted weights.** Build them with
  `NR_GPU=rdna3`; do not use the RDNA4 optimized deltas or the single-configuration RDNA4 overlays for that package.
- **No D3D device or swap chain inside the game's process** on Windows (NR Control): OptiScaler's hooks
  take them for the game's. `nr_present_probe.exe` finds DXGI's methods in a process of its own.
- **Weight packing.** A new kernel that reads weights must be added to the host's weight packing
  (`nr_graph.cpp`); otherwise it runs on unpacked data and its results are meaningless.
- **Reproducible shaders.** `fetch_deps.sh` pins glslang 16.5.0; with it `build_network.py` produces the
  same SPIR-V bytes every time. RenoDX's shaders (`linux/shaders/renodx`, the RenoDX style) are built
  with the pinned Slang 2026.19 by `linux/build/build_renodx.sh`. After a change that should not alter
  the arithmetic (refactor, comments, scheduling of independent work), compare the `.spv` files before
  and after.

## RDNA3

- `linux/shaders/rdna3/` is the RDNA3 network (e4m3 values held as FP16, see README.md); `rdna4/` is not
  touched by it. Build scripts take `NR_GPU=rdna3`; the host is gated by `NR_ARCH_RDNA3`.
- Run `python3 linux/test/check_rdna3.py --models DIR` (DIR: `CC_SILVER_AARDWOLD.bin` and `CC_SMALL_FP8.bin`) before and
  after any change to it, to `nr_graph.cpp`, `nrvk.hpp`, `nr_runtime.cpp` or the planner. A change that leaves the
  arithmetic alone must be EXACT; a change that does not is a new golden and needs a reason in the commit. Time kernels
  with the GPU idle.
- A raw 32-bit view of an arena (counters, sync words, scale tables) goes at alias binding 16 plus the arena's
  binding, never next to an e4m3 view: the e4m3 bindings read the FP16 twin buffer. The int4 data's views are such.
- The twins belong to the arenas (`GraphAct::twin`, `GraphArenas::wgt_e`). Code that makes, zeroes, frees or swaps an
  arena does the same to its twin (`make_act`, `use_twins`, `upload_weight_twin`); one that forgets compiles, runs and
  gives a wrong picture. Upstream changes here merge without a conflict: `linux/test/run_memory` is what finds them.
- The int4 levels (`pipelines-CC_*.json`, `NR_INT4=1` on the host): every int8 fragment in those kernels is multiplied
  twice with `NR_I4_MMA2` (the second marked saturating): the host rewrite turns the pair into the two halves of the
  fragment and refuses a pipeline whose WMMAs are not in marked pairs, so a WMMA added outside `NR_I4_MMA2` fails the
  build of that pipeline.
- `windows/shaders/rdna3` is upstream's copy for Windows. The Linux network's SPIR-V is byte for byte what its records in
  `windows/data/aco/rdna3` are named after (FNV-1a 64), but for the `_grade_accel` pipelines and
  `CC_SMALL_FP8_OPTIMIZED`'s `vitattn` (`NR_VTAIL`), which only Linux has: an upstream fix there shows as a hash that no
  longer matches.

## Performance work on RDNA4 (RADV / ACO)

Measured facts worth knowing before changing kernels:

- FP8 WMMA and VALU instructions do not overlap on RDNA4, not even across waves. Frame time is roughly
  WMMA time + VALU time + load time + idle time; saving VALU instructions saves time directly.
- ACO turns per-tile guards and uniform-looking branches it cannot prove uniform into phi copies and
  extra VGPRs; a "cheap" skip can cost occupancy. Count VGPRs and waves in the ISA
  (`RADV_DEBUG=shaders`) before and after.
- Wave arbitration is oldest-first: in persistent kernels, the second workgroup on a CU runs much slower
  than the first.
- Keep every LDS `coopMatLoad` stride and offset 16-byte aligned: the Windows compiler reads fragments
  with 8-byte-aligned paired loads and otherwise reads unwritten padding.
- Measure frame time over many frames and several runs at the same clocks (the log's per-frame GPU
  time); a single fastest run is not a result.

## Versions and releases

- The version comes from git tags only (`*/build/version.sh`): tag `v0.0.1` builds as `0.0.1`, later
  commits as `0.0.1-3-g1a2b3c4`. Package names and the DLLs' log lines carry it.
- Releasing: `git tag v0.0.2 && git push origin v0.0.2`. CI (`.gitlab-ci.yml`) builds the Linux packages
  and the Windows package and publishes a GitLab release (the packages in the project's generic package
  registry). For a Linux-only release, set the CI/CD variable `WINDOWS_PACKAGE` to `off` first
  (`glab variable set WINDOWS_PACKAGE off`).
  A tag with `-win-` in it (`v0.0.4-win-preview`) is a Windows-only release: CI builds no Linux packages.
  A tag with `-linux-` in it (`v0.0.6-linux-preview`) is a Linux-only release: CI builds no Windows package.
- Every package has `compat.json` at its root (`component`, `layoutSchema`) for tools that install it. Raise
  `layoutSchema` in that platform's `build_package.sh` when a path in the package moves or is renamed (added files
  do not count).

## Style

- Comments and user-facing text in English. Comments explain why (the measurement, the trap), not
  what the next line does.
- No internal version tags or references to files that are not in this repository.
- Package text (`*/package/README.txt`, installer messages) stays short and plain.
