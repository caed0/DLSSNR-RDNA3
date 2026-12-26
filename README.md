# DLSSNR-AMD on RDNA3 (Linux)

This fork runs DLSSNR-AMD's neural rendering network on AMD Radeon RX 7000 cards (RDNA3, gfx11),
which have no FP8 matrix instructions. This RDNA3 port targets Linux and Proton; Windows is maintained
as a separate implementation.
It is independent of, and is not affiliated with or supported by, NVIDIA or AMD. This is early
software with limited testing: expect compatibility or performance problems on untested games,
cards, drivers and Proton versions. Do not use it in online games with anti-cheat. It is provided
without warranty; see [LICENSE](LICENSE).

- Based on upstream v0.1.2-alpha-hotfix. RDNA3 keeps this port's earlier optimized network variants, levels
  and matched weights; the new fitted RDNA4 optimized networks are not substituted. The supported networks are
  `CC_SMALL_FP8` (the default), `CC_SILVER_AARDWOLD`, and [the optimized ones](#the-optimized-networks) at every level.
- **Tested on an RX 7900 XT** (Mesa 27.0.0-devel, RADV) with the checks below. Earlier versions of this port were
  tested on an RX 7900 XTX (Mesa 26.2.3), and in one game ([below](#in-game-results)). Other RDNA3 cards should work and are untested.
- **Not tried in a game on RDNA3 yet:** the upstream frame reuse, Even frame pacing, Anti-Latency, HDR formats,
  and NR Control with NVIDIA Streamline. The 0.1.2-alpha-hotfix host/runtime changes are integrated, but these
  paths have not been validated in-game on RDNA3.
- Verified on single frames against NVIDIA's own output, with the frames and settings of
  [docs/ngx-verification](docs/ngx-verification/NGX-VERIFICATION.md), at 1080p / 1440p / 4K: `CC_SMALL_FP8`
  49.43 / 49.55 / 50.62 dB (RDNA4: 49.15 / 49.40 / 50.59), `CC_SILVER_AARDWOLD` 45.62 / 47.93 / 49.11 dB
  (RDNA4: 45.56 / 47.99 / 49.06). Moving sequences have not been run on RDNA3.
- This port's own temporal reuse (`[Reuse]` Every and Gate) is gone: upstream's Frame reuse, Unidirectional, does the
  same with 1 to 7 reused frames.

## What it costs

The network's time per frame on an RX 7900 XT, one pass, wall time from submit to completion (medians of three runs of
40 passes each, Mesa DPM auto with no manual clock lock), and PSNR against NVIDIA's output of the same model.
Measured 2026-12-26 with `check_rdna3.py --perf 40`:

| | 1080p | 1440p | 4K |
| --- | --- | --- | --- |
| `CC_SMALL_FP8` (the default) | 10.5 ms, 49.43 dB | 17.1 ms, 49.55 dB | 37.6 ms, 50.62 dB |
| `CC_SMALL_FP8_OPTIMIZED`, Quality | 9.4 ms, 46.55 dB | 15.6 ms, 46.70 dB | 34.2 ms, 47.88 dB |
| `CC_SMALL_FP8_OPTIMIZED`, Performance | 9.3 ms, 46.09 dB | 15.2 ms, 45.19 dB | 32.1 ms, 44.78 dB |
| `CC_SMALL_FP8_OPTIMIZED`, Ultra Performance | 8.6 ms, 44.54 dB | 14.6 ms, 43.94 dB | 30.2 ms, 43.15 dB |
| `CC_SILVER_AARDWOLD` | 17.3 ms, 45.62 dB | 30.2 ms, 47.93 dB | 66.2 ms, 49.11 dB |
| `CC_SILVER_AARDWOLD_OPTIMIZED`, Quality | 16.1 ms, 44.69 dB | 27.8 ms, 46.47 dB | 61.1 ms, 46.82 dB |
| `CC_SILVER_AARDWOLD_OPTIMIZED`, Balanced | 15.4 ms, 43.41 dB | 27.0 ms, 45.99 dB | 59.2 ms, 46.11 dB |
| `CC_SILVER_AARDWOLD_OPTIMIZED`, Performance | 15.1 ms, 43.67 dB | 26.4 ms, 45.46 dB | 57.8 ms, 45.30 dB |
| `CC_SILVER_AARDWOLD_OPTIMIZED`, Ultra Performance | 14.6 ms, 42.57 dB | 25.6 ms, 44.15 dB | 56.5 ms, 44.82 dB |

Each value is the median of three independent full-suite runs of 40 timed network passes per resolution. Every run
passed the exact-output checks.

The two models are scored against different NVIDIA outputs, so their dB are not on one scale. An RX 9070 XT
(RDNA4) takes 12.67 ms for `CC_SMALL_FP8` at 4K. The part of the frame the game itself needs is on top of this.

Running the network at a lower resolution than the frame is the lever for 4K: Resolution in NR Control
(`NRResolutionScale` for the RenoDX style, `model_scale` for the wilsjo2 style). Frame reuse is the other: the network
then runs on part of the frames only.

The FP16 twins (below) make the network's working memory and weights three times the RDNA4 build's: at 4K 2.1 GB for
`CC_SMALL_FP8` and 2.5 GB for `CC_SILVER_AARDWOLD`, images not counted.

## Remeasured 0.0.6 baseline

The [mauri870/DLSSNR-RDNA3 0.0.6 release](https://github.com/mauri870/DLSSNR-RDNA3/releases/tag/0.0.6)
was remeasured on this same RX 7900 XT and Mesa 27.0.0-devel RADV driver, using the old release's own test harness.
Both releases use the same fixed input frames and 40 timed network passes per sample; each value below is the median
of three runs with DPM on auto and no manual clock lock. All current-branch runs passed their exact-output checks. 0.0.6's harness
measures 1080p, 1440p and 4K, not 720p.

| Network / level | 0.0.6 on RX 7900 XT (1080p / 1440p / 4K) | Current branch build on RX 7900 XT (1080p / 1440p / 4K) | Observed difference (current - 0.0.6, ms) |
| --- | --- | --- | --- |
| `CC_SMALL_FP8` | 10.2 / 17.0 / 37.7 | 10.5 / 17.1 / 37.6 | +0.3 / +0.1 / -0.1 |
| `CC_SILVER_AARDWOLD` | 17.4 / 30.5 / 66.9 | 17.3 / 30.2 / 66.2 | -0.1 / -0.3 / -0.7 |

Only the base networks available in both releases are compared here. The differences above compare measurements on the
same GPU, driver and timing procedure; they are observed results, not guaranteed game-time changes. The original 0.0.6
release-note timings were recorded on an RX 7900 XTX and are not used as this baseline.

## Upstream RDNA4 timing reference

The upstream README reports these Linux, network-only GPU times on an RX 9070 XT (RDNA4), measured in game.
The measurements span the upstream versions listed in that README. The table above is this RDNA3 port on an
RX 7900 XT, measured with the offline test harness. These are different GPUs and measurement paths, so the
side-by-side values are context, not a controlled benchmark or a direct speed ratio.

| Network / level | Upstream RDNA4, 1080p / 1440p / 4K | RDNA3 port, 1080p / 1440p / 4K |
| --- | --- | --- |
| `CC_SMALL_FP8` | 3.27 / 5.53 / 12.67 ms | 10.5 / 17.1 / 37.6 ms |
| `CC_SMALL_FP8_OPTIMIZED`, Quality | 2.90 / 4.84 / 11.09 ms | 9.4 / 15.6 / 34.2 ms |
| `CC_SMALL_FP8_OPTIMIZED`, Performance | 2.70 / 4.47 / 9.78 ms | 9.3 / 15.2 / 32.1 ms |
| `CC_SMALL_FP8_OPTIMIZED`, Ultra Performance | 2.46 / 4.31 / 9.24 ms | 8.6 / 14.6 / 30.2 ms |
| `CC_SILVER_AARDWOLD` | 5.60 / 9.70 / 21.89 ms | 17.3 / 30.2 / 66.2 ms |
| `CC_SILVER_AARDWOLD_OPTIMIZED`, Quality | 4.89 / 8.44 / 18.77 ms | 16.1 / 27.8 / 61.1 ms |
| `CC_SILVER_AARDWOLD_OPTIMIZED`, Balanced | 4.55 / 8.08 / 18.21 ms | 15.4 / 27.0 / 59.2 ms |
| `CC_SILVER_AARDWOLD_OPTIMIZED`, Performance | 4.40 / 7.70 / 17.32 ms | 15.1 / 26.4 / 57.8 ms |
| `CC_SILVER_AARDWOLD_OPTIMIZED`, Ultra Performance | 4.20 / 7.55 / 16.90 ms | 14.6 / 25.6 / 56.5 ms |

Source: [upstream v0.1.1-alpha-hotfix README](https://gitlab.com/mochizuki0323/DLSSNR-AMD/-/raw/v0.1.1-alpha-hotfix/README.md).

## Performance notes in releases

GitHub release notes provide a concise overview, a full-changelog link and a frame-time comparison. The
overview is maintained in [`docs/performance/rdna3.json`](docs/performance/rdna3.json) alongside the
measurements. Before each release, update its tag, overview, timings and hardware/method details with fresh
results.

## Companion project

[dlssnr-pytorch](https://github.com/mauri870/dlssnr-pytorch) is an independent PyTorch implementation of the
same network. It reads the weights out of your own copy of `nvngx_dlssnr.dll` and reproduces NVIDIA's output on
the frames of [docs/ngx-verification](docs/ngx-verification/NGX-VERIFICATION.md) to 45.5 to 49.1 dB. It served
here as a second implementation to check this one against, and as the place to run the experiments that need
a network that can be modified: the gain of the edit at a reduced model resolution, the upper bound set by a
band-limited edit, which blocks the picture depends on, what an int8 or low-rank network would lose, and what
replacing a layer would cost. Where both ran, they agree: the 50 % model resolution frame scores 35.29 dB
against NVIDIA in the PyTorch test that fitted the gain and in the Vulkan build.

## How it works on a card without FP8

The network is e4m3 (FP8) at every operation boundary. Every e4m3 value is exactly an FP16 value, so the
RDNA3 build holds them as FP16 and multiplies them in the FP16 matrix instructions with FP32
accumulation. The products are the ones the FP8 instructions form. What the FP8 hardware did in a
conversion (round to nearest even, saturate at 448) is done in ALU instructions: a constant whose ulp is
the e4m3 step is added and subtracted, which the adder rounds to nearest even by construction. The constant
is the same positive 1.5 * 2^(E+20) (2^(E+7) in f16) whatever the sign of the value, so no sign has to be
copied into it. It is checked against a bit-level rounding over every f32 bit pattern and every pair of f16 patterns
(`linux/test/e4m3_round_test`), and against the reference over every f16 input. A NaN input is not
preserved; none reaches a quantiser in the network.

The rounding has a second spelling with the same bits (`NR_QUANT_FMA`, `e4m3_emul.glsl`): one
`v_and_or_b32` and one max build the constant divided by 2^20 (2^7 in f16), and two FMAs scale it in
place of the add and subtract, one vector instruction a value less. Which spelling a kernel is faster
with is measured, not predicted, so `pipelines.json` sets it per pipeline.

The RDNA4 shaders are not touched: the RDNA3 network is `linux/shaders/rdna3/`, built with
`linux/build/arch/rdna3.sh`. Three properties of gfx11 had to be measured, and the RDNA4 shaders assumed
none of them: an accumulator component `c` of lane `l` is element `(2c + l/16, l%16)`; an A or B fragment
holds sixteen components per lane, so an accumulator cannot be copied component by component into the
next stage's operand; and the matrix instruction computes output row `m` from lane half `m%2` alone, that
half's A row `m` and that half's copy of every B column (`linux/test/wmma_half_probe`, run by
`check_rdna3.py`). The last one means the two halves may hold their operands in different k orders as
long as each half's A rows and B columns agree, and swapping the elements of every k pair is bit-identical
to the plain product (0 differences over 102400 random e4m3-valued elements). The kernels use that: an
operand built from an accumulator puts (own, partner) into every pair, so the upper half holds every k
pair swapped, and the host stores the odd rows of the weight tiles such operands meet with their k pairs
swapped (`kswap` in `shader-constants.txt`; `NR_OP_KSWAP` in `fswin_t.comp`). A build that answers the
probe differently cannot run these kernels. The host keeps an FP16 twin of the activation arena and of the weights next to the
byte arenas, indexed like them, and binds it to every binding whose block holds e4m3 data. A twin belongs to the arena it
shadows and is shared, zeroed, freed and made again with it (`nr_graph.cpp` `use_twins`; `linux/test/run_memory`). Raw 32-bit
views of an arena (tile counters, sync words, scale tables) live at alias binding 16 plus the arena's
binding and always get the arena itself.

## What made it faster

Everything below is verified with `linux/test/check_rdna3.py` and, except where stated, the pictures are
bit-identical before and after. 4K network time of `CC_SILVER_AARDWOLD` on an RX 7900 XTX, ms:

| Step | Before | After |
| --- | --- | --- |
| first working version | | 116 |
| e4m3 rounding by a magic constant instead of about sixteen ALU instructions a value | 116 | 84 |
| C=32 kernels on two waves a window instead of one, the MLP streamed through its hidden fragments, the stage-1 k loop kept rolled at C=64 and C=128, the C=256 upsample projection k-outermost | 84 | 62 |
| ViT contraction GEMM and C=512 attention in 256 VGPRs | 62 | 58 |
| the e4m3 rounding constant positive for either sign (about 7 % fewer vector instructions in all, 2 % of the frame) | 58 | 56 |
| register operands built with every k pair swapped (one permute and two packs a pair instead of one permute, two selects and two packs; the weight tiles they meet are stored to match), and the ViT FFN expand on eight waves of 2x4 fragments instead of four of 4x4 (no spill) | 56 | 55.5 |

In this release, the FMA spelling of the rounding (`NR_QUANT_FMA`) is selected only in the kernels it helps. Against
the immediately preceding build on an RX 7900 XT, `CC_SILVER_AARDWOLD` at 4K drops from 67.0 to 66.3 ms; across the
networks and resolutions the measured changes range from 0.1 to 1.5 % faster. Outputs remain bit-identical. This
small difference is close to measurement variability; it is not a game-frame-rate claim. Setting it in every pipeline
gains less: `fswinpup256` is 0.3 ms slower with both forms than with the f32 one alone.

What mattered, most important first:

- Register spills were the main cost. An f16 fragment takes eight VGPRs, twice what an FP8 fragment
  took on RDNA4, and the RDNA4 tile shapes sat at the 256-VGPR limit and spilled hundreds of scratch
  instructions each. Fewer fragments a wave (two waves a window, a smaller GEMM tile, a loop that the
  compiler must not unroll) removed the spills and gave 1.5 to 3 times on the kernels concerned. The
  ViT contraction ran at a third of its sibling's speed for the same arithmetic until its tile was fixed.
- On this hardware matrix and vector instructions do not overlap, not even within a wave: a kernel's
  time is its matrix cost plus its vector cost (a WMMA is about 36 cycles of SIMD time), and the C=32
  kernels are about 91 % busy on that sum. Occupancy stops mattering once the spills are gone, which is
  why the remaining gains are in cutting vector instructions, not in scheduling.
- The persistent C=64/128/256 runs are faster than per-layer dispatches on this card too (8.6 ms
  against about 12.4 ms for the C=64 layers).

## Where the time goes now, and the floor

`CC_SILVER_AARDWOLD` on an RX 7900 XTX: the network is about 3.5 TFLOP at 4K. At the 123 TFLOPS matrix peak that is 28 ms, and 38 ms at a
realistic 75 %, against 56 ms now. By family at 4K (ms of the frame, share of the matrix peak reached):

| Kernels | ms | Peak reached |
| --- | --- | --- |
| C=256 persistent runs (fswinpds256, fswinpup256) | 9.6 | about 73 % |
| C=128 persistent runs | 8.6 | about 63 % |
| C=64 persistent runs | 8.0 | about 44 % |
| C=32 layers and the image pre/post blocks (the same body over 4x the windows) | 17.5 | about 50 % |
| ViT and C=512 GEMMs, attention, FFN | 11 | 45 to 90 % |

The C=64 runs are limited by LDS occupancy (8 KB a wave, four waves a SIMD) and cannot be raised exactly:
both 64-token buffers are live in the same stage and every wave reads both.

## The optimized networks

Upstream's faster versions of the two models (main README, `CC_SMALL_FP8_OPTIMIZED` and `CC_SILVER_AARDWOLD_OPTIMIZED`),
with every level of their optimized layers. They replace this port's int4 mixed network, as they did upstream. Their
weights are made at install from your model and are the same files as on RDNA4, checked against the same SHA-256; the
int4 tables are calibrated on the FP8 network, whose e4m3 values this build reproduces.

What is different from RDNA4 (`linux/shaders/rdna3/pipelines-CC_*.json`): the int4 Swin runs keep one hidden row group at
a time, the int4 ViT layers load two record banks instead of four, and `CC_SILVER_AARDWOLD_OPTIMIZED`'s Ultra Performance
runs the encoder's C=256 layers on a pipeline of their own (`fswin256q`).

They gain less than on RDNA4: at 4K 8 / 14 / 19 % for `CC_SMALL_FP8_OPTIMIZED`'s three levels and 7 / 10 / 13 / 15 % for
`CC_SILVER_AARDWOLD_OPTIMIZED`'s four.

How the int4 layers run on gfx11:

- **The instruction.** gfx11 has `v_wmma_i32_16x16x16_iu4`, K = 16, and it runs at twice the rate of iu8 and f16:
  249 against 131 to 134 TOPS (`linux/test/wmma_rate/run.sh`). gfx12 has the K = 32 form instead, a one-byte opcode
  swap of the iu8 one. Vulkan has no int4 matrix type, so the shaders multiply int8 fragments whose bytes hold two
  nibbles, and the host rewrites the opcode in the pipeline binary (`VK_KHR_pipeline_binary`, which RADV has;
  `nrvk.hpp` `rewrite_iu4`, markers `g_<name>.spv.iu4`, 0xcc44 to 0xcc45).
- **Half an operand.** The iu4 form reads the first two of an int8 operand's four registers: 16 nibbles of the 32 a
  fragment holds. A fragment filled with 8 bytes and 8 zeros wastes half its registers, and the kernels were
  at 256 VGPRs already: 8,000 to 14,000 scratch instructions in the persistent runs. So a fragment holds
  16 bytes and is multiplied twice into the same accumulator, the second time marked saturating
  (`NR_I4_MMA2`; a nibble accumulation never saturates). The mark is the instruction's clamp bit; the rewrite clears
  it and points the marked WMMA at the other two registers of both operands. An earlier version matched the pairs by
  register and broke whenever the compiler spilled between the two; the mark is in the instruction. The
  rewrite counts the marked and the unmarked and refuses a pipeline where they differ, and it matches the whole
  WMMA encoding, not the opcode word alone: that pattern also appeared twice in a 2,688-WMMA kernel's data.
- **Records.** The weight and activation records are RDNA4's (512 bytes, slot l is row l%16, bytes 8(l/16)..+7 of
  two steps); a gfx11 lane loads slots r and r + 16, whose first halves make fragment 0 and second halves fragment 1.
  An accumulator component is channel 2c + l/16, not 8(l/16) + c, so the folds index that way and the
  wave-wide epilogue goes through `nr_rows8` first.
- **Where the int4 copies live.** In the Swin runs the x and y copies are `uint` views of `lds_y`. They sit at
  byte max(32C, 8 KB): the K and V staging is FP16 here, 8 KB at every width, where upstream's is 4 KB. The y copy is
  built after the barrier that ends the contraction loop, because that loop still reads the middle output out of
  `lds_y` here (it does not on RDNA4), and read back from `lds_x`, where a gfx11 B fragment has the channels in
  order.
- **Registers.** An FP16 fragment is twice an FP8 one, so the int accumulators are kept to one hidden row group at
  a time (`NR_EXPAND_GROUP=1`, one token tile at a time in the expansion), and the loops that would hoist the weight
  loads are kept from it. 700 scratch instructions remain in the two 256-thread runs (280 without int4).
  Doing the Q and K products one token tile at a time as well spilled more.

Limits: the int4 levels need `VK_KHR_pipeline_binary` and `VK_KHR_maintenance5` on the game's device (the OptiScaler route
adds them itself; on the ReShade routes the Vulkan layer in the launch options the installer prints does), and their
first start takes longer (the rewritten pipelines are cached in the level's `pipeline-binaries/`). `NR_NO_PERSIST=1`, a
diagnostic, gives a wrong picture at `CC_SILVER_AARDWOLD_OPTIMIZED`'s Balanced and Performance: `fswin256` then also runs
decoder layers that have no int4 tables.

## What did not work

Each of these looked promising and did not pay off.

- Quantising an f32 accumulator through f16 (a packed rounding) in place of rounding it directly: no
  faster, and the same fidelity against NVIDIA.
- Raising workgroup counts or the straggler fraction of the persistent runs: residency is limited by
  LDS, not by the count. Rolling more k loops than the stage-1 one: within 1 %, and rolling the
  hidden-fragment loop is 8 to 10 % slower because indexing a fragment array by the loop variable sends
  it to scratch.
- Four waves a window at C=32; moving the expand hidden tile through LDS (VALU 7 % lower, but the
  register count rises and the kernel is 10 % slower); removing the hi-lane selects entirely (0 %).
- A weight-cache-friendlier record layout (1.4 %); the memory system is not the limit anywhere that was
  measured.
- Hiding vector work behind matrix work by scheduling: a microbenchmark with half the workgroups doing
  only WMMA and half only vector ALU takes 11.9 ms, where running them one after the other takes 11.8 ms
  and a real overlap would take about 6.3 ms. The two serialise across waves as well as within one.
- Turning the e4m3 rounding off. Keeping the values at float16 in every kernel that quantises
  (`NR_QUANT_F16_ONLY=1`) takes the 4K frame from 59.3 to 53.9 ms (9 %) and the score against NVIDIA from
  49.0 to 38.5 dB; dropping the clamp to 448 as well gives 53.3 ms and the same score. At 50 % model
  resolution it saves 1.5 ms for 0.25 dB. The rounding is part of the fidelity, and since it was reduced to
  a few instructions it is a small part of the time.
- INT8 matrix instructions instead of FP16: on RDNA3 they are not faster. `linux/test/wmma_rate/run.sh` times
  16x16x16 cooperative-matrix multiplies on an RX 7900 XTX and gets 131 to 135 TFLOPS in f16 and 132 to 140 TOPS
  in int8, so int8 would only change the memory traffic, and a simulated int8 network loses 1 to 2.6 dB
  against NVIDIA. The iu4 form of the same multiply is twice as fast, which is what [the int4 layers](#the-optimized-networks)
  use.
- Other tile shapes for the `gemmprojw` GEMM that keep the host's 64x128 tile: the best gains 0.15 ms on
  one of its two uses and loses 0.4 ms on the other. The frame time itself varies by about 0.1 ms from
  run to run.

## What is left

Gains still available at 4K, none of them large:

- The k-pair swap above left the C=32 kernels at 240 VGPRs instead of 216 (six waves a SIMD instead of
  seven; LDS allows eight), which is why they gained 1 to 2 % where a timing-only build gained 3 to 4 %.
  No define found that brings them back; the demand is 225 to 231 before scheduling.
- The persistent C=64/128/256 kernels spill 95 to 112 VGPRs each (RADV `shaderstats`; the quantised K
  and V fragments, 24 f16 fragments of operands are 192 VGPRs on their own). Moving V through LDS cuts
  the spill by ten and is a wash in time, so the scratch traffic is cheap; the lever would be a smaller
  operand set, not fewer spills.
- The attention softmax epilogue still spills (about 0.3 ms), and `vitattn` is vector-bound at about 44 % of
  the matrix peak.
- Skipping the e4m3 rounding in selected kernels. `NR_QUANT_F16_ONLY=1` (off by default, in
  `linux/shaders/rdna3/include/e4m3_emul.glsl`) keeps the clamp to 448 and stops rounding onto the e4m3
  grid. Built into the post block, `fswindsp32nh`, `fswinfusedup32nh`, `fswin32` and `fswinpup64` it takes the
  4K frame from 60.2 to 58.5 ms and the score against NVIDIA from 49.02 to 48.38 dB. The picture changes,
  so using it means a new golden; no pipeline uses it.
- An f16 activation instead of the f32 one in the C=32 body would save about 0.5 ms and is a new golden
  (the three frames then score 45.50, 48.11 and 49.00 dB), so it is a decision, not a free change.

## Getting the model

The weights are NVIDIA's and are not in this repository. The installer extracts them from
`nvngx_dlssnr.dll`. A zip that contains it can be downloaded from
<https://github.com/yumlevi/renodx-dlss-installer/releases/download/latest/streamline.zip>
(`streamline/nvngx_dlssnr.dll` in the zip). It is a different build of the DLL from 310.8.0, but its
weights are byte for byte the ones this project is tested with, and the installer only accepts a DLL
whose extracted model matches the pinned hashes. Do not commit the zip or anything made from it.

## Building

Everything that goes into a package is cross-compiled on Linux. Needed: git, curl, tar, python3, cmake,
ninja, g++ and the mingw-w64 cross compiler (`x86_64-w64-mingw32-g++`; `i686-w64-mingw32-g++` as well for a
32-bit package). On Ubuntu: `sudo apt install git curl python3 cmake ninja-build mingw-w64 g++`. This
branch was built and tested on an Arch-based system with Mesa 26.2.3. Do not substitute your distribution's
glslang: `fetch_deps.sh` puts glslang 16.5.0 into `toolchain/`, the build uses that one, and the SPIR-V is
reproducible only with it.

```
git clone <this repository> && cd DLSSNR-RDNA3 && git checkout rdna3
bash fetch_deps.sh                        # pinned third-party sources and glslang 16.5.0 -> toolchain/, artifacts/ref/
bash linux/build/build_vulkan_loader.sh   # the patched Vulkan loader the vulkan and dx9 routes ship
NR_GPU=rdna3 bash linux/build/build_package.sh
```

`build_package.sh` builds the network shaders (`linux/build/build_network.py rdna3`), the host code, the
ReShade add-on, the OptiScaler DLLs and the model tools, and writes
`linux/package/DLSSNR-AMD-<version>-x86_64.tar.gz`. The version comes from the git tags
(`linux/build/version.sh`; `-dirty` is appended when the tree has changes). `toolchain/`, `artifacts/` and
`build/` hold downloaded and generated files and are never committed.

- `NR_GPU=rdna3` selects the RDNA3 network: the host is compiled with the defines in
  `linux/build/arch/rdna3.sh` and the shaders with `linux/shaders/rdna3/pipelines.json`. They have to
  agree (`shader-constants.txt` ties them together) and the runtime refuses a shader folder that does not.
  Without it the build is the RDNA4 one.
- The RDNA3 package selects its compatible optimized weight deltas from
  `linux/data/CC_*_OPTIMIZED/rdna3/`; RDNA4 continues to use the upstream 0.1.2 data at each network's root.
- The package carries no model; `install.sh --dll` extracts it from your own DLL. To build one with a model
  you extracted yourself, for your own use, set `NR_MODEL_SILVER_AARDWOLD=/path/to/CC_SILVER_AARDWOLD.bin` and
  `NR_MODEL_SMALL_FP8=/path/to/CC_SMALL_FP8.bin`. Do not share it.
- `NR_ARCH=i686` builds the 32-bit package for 32-bit games. It has no OptiScaler route; it builds
  and has not been run on RDNA3.
- Only the network shaders: `python3 linux/build/build_network.py rdna3`, with `--network <name>` for an optimized one.
- `windows/` is not part of this port. Upstream's own RDNA3 support there (`windows/shaders/rdna3`, run as machine code
  made in advance) started from this port's shaders; the optimized networks' RDNA3 shaders here come back from it.

## Installing

Unpack the package, then point the installer at the folder with the game's exe and at the zip:

```
bash install.sh "<folder with the game's exe>" optiscaler --dll streamline.zip
```

The routes are the main project's: `optiscaler` for games with a DLSS, FSR or XeSS option, `reshade-feeder` for
D3D10/11/12 games without one, `reshade-feeder-vulkan` for Vulkan and D3D9 games. The installer prints the Steam launch
options for the route and how to remove it.
Mesa 26.2 or newer and GE-Proton 11-7 are the tested versions. Logs are `dlssnr-amd.log` and
`OptiScaler.log` or `ReShade.log` in the game folder. NR Control (End; on the ReShade routes the Add-ons page, Home)
switches the network, its level and its resolution in game.

## Checking a change

```
python3 linux/test/check_rdna3.py --models DIR                          # build, then every network against its golden
python3 linux/test/check_rdna3.py --models DIR --network CC_SMALL_FP8   # one of them (repeat for more)
python3 linux/test/check_rdna3.py --models DIR --perf                   # also the time per frame
python3 linux/test/check_rdna3.py --models DIR --network CC_SMALL_FP8 --profile   # and of every kernel at 4K
python3 linux/test/check_rdna3.py --models DIR --network CC_SMALL_FP8 --isa       # instruction mix, VGPRs, spills
```

`DIR` holds `CC_SILVER_AARDWOLD.bin` and `CC_SMALL_FP8.bin` (`extract_model.sh`). The script builds the networks and the
host, runs the e4m3 quantiser against the reference over every input, compares the made weights with their SHA-256, builds
every int4 pipeline, and runs the ways one network's memory serves several runtimes (`run_memory`: resize, network
switch, offload), each of which must give the bytes of a runtime built alone. Then, for every network, the three NVIDIA
frames run twice each, 1080p through the engine path as well, and every activation value at 1080p is hashed.

A change that does not alter the arithmetic (tile shape, occupancy, register allocation, scheduling) must come out EXACT;
one that reorders a sum may come out CLOSE (`--tolerance close`, the two models' own networks only); anything else fails
and the first changed layer is named. `--update-golden` records a new golden, which is a decision to make and explain in the
commit. `sweep_defines.py` times a few pipelines rebuilt with other defines, and `wmma_rate/` the matrix throughput of the
card. Run timings with the GPU otherwise idle: a game running on the same card makes them meaningless.

## In-game results

Call to Arms - Gates of Hell: Ostfront (Direct3D 11 under Proton, ReShade route with the VORT motion
vectors and generic depth), 3840x2160 with every setting at maximum, RX 7900 XTX, Mesa 26.2.3,
`CC_SILVER_AARDWOLD`, an earlier version of this port:

| Setting | Frame rate | Frame time | Added by the network | Offline, same setting |
| --- | --- | --- | --- | --- |
| Neural rendering off | 112 fps | 8.9 ms | | |
| Model resolution 100 % | 15 fps | 66.7 ms | 57.8 ms | 57.5 ms |
| Model resolution 50 % | 37 fps | 27.0 ms | 18.1 ms | 16.4 ms |

The time the network adds in the game is what `check_rdna3.py --perf` measures offline, to
within a millisecond or two, so a millisecond saved in the harness is a millisecond in the game. That
also gives the frame rates to expect from the other settings in this game, which have not been run:
about 45 fps at 37.5 % (8.9 + 11 ms) and about 60 fps at 25 % (8.9 + 8 ms); 75 % would be about 23 fps.
The add-on finds the motion vectors and the depth buffer and reports its own GPU cost, which agrees.
