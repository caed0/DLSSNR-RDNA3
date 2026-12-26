#!/usr/bin/env python3
"""Does the RDNA3 build still compute the right picture?  Run before and after any kernel or host change.

    python3 linux/test/check_rdna3.py --models DIR                          # every network against its golden
    python3 linux/test/check_rdna3.py --models DIR --network CC_SMALL_FP8   # one of them (repeat for more)
    python3 linux/test/check_rdna3.py --models DIR --perf                   # also the time per frame
    python3 linux/test/check_rdna3.py --models DIR --network CC_SMALL_FP8 --profile   # and of every kernel at 4K
    python3 linux/test/check_rdna3.py --models DIR --network CC_SMALL_FP8 --isa       # instruction mix, VGPRs, spills
    python3 linux/test/check_rdna3.py --models DIR --update-golden          # record the current state
linux/test/sweep_defines.py times a few pipelines rebuilt with other defines, without the full check.

DIR holds CC_SILVER_AARDWOLD.bin and CC_SMALL_FP8.bin, which linux/package/model-tools/extract_model.sh writes from your
own nvngx_dlssnr.dll 310.9.16 (dlssnr.bin and dlssnr-small.bin, their names before 0.0.7, are taken too). NVIDIA's
weights are not in the repository. The optimized networks' weights are made from the two as install.sh makes them.

What it runs, on the first discrete GPU:
  1. the e4m3 quantiser and decoder of linux/shaders/rdna3 against the host's reference over every f16
     input, the f32 and packed-f16 rounding forms against the bit-level rounding over every f32 bit
     pattern and every pair of f16 patterns (4 billion each), all of it also as NR_QUANT_FMA=3, and the lane halves the WMMA reads its
     operands from (wmma_half_probe), which the operand layout of the kernels depends on;
  2. the made weights against the SHA-256 the package ships (those of RDNA4: the arithmetic is the same);
  3. every int4 pipeline built with its WMMA rewrite (int4_pipelines), also those no frame below dispatches;
  4. the ways one network's memory serves several runtimes - resize, network switch, offload (run_memory);
  5. per network, the three single frames of docs/ngx-verification (1080p, 1440p, 4K) through nr::Runtime,
     each twice (a result that changes from run to run is a race, not a result), and 1080p through the
     engine path an upscaler host uses;
  6. per network, every activation value at 1080p, hashed (`nr_graph --value-stats`), which names the first
     layer to change when a picture does.

How a frame is judged:
  EXACT  the output is bit-identical to the golden. Required of any change that does not alter
         arithmetic: occupancy, scheduling, tile shape, memory layout, barrier placement.
  CLOSE  not identical, but within 60 dB of the golden and above the floors against NVIDIA's own output
         (PSNR 0.15 dB and SSIM 0.0005 under the golden's). The most a change may do that reorders a sum.
         Accepted only with --tolerance close, and the changed layers are listed so it is a decision.
         Only the two networks of the DLL have golden pixels to measure it with (the *_dlssnr-amd-rdna3.png
         files of docs/ngx-verification); an optimized network is EXACT or FAIL.
  FAIL   anything else, and any frame that differs between two runs.

The golden is linux/test/golden/rdna3/: output hashes and scores (frames.json) and the layer hashes
(layers-<network>.txt). A driver that compiles a kernel to another order of the same sum changes both.

Needs g++, glslang, the Vulkan headers and loader, python3 with numpy and PIL.
"""
import argparse, hashlib, json, os, re, shutil, subprocess, sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
BUILD = ROOT / "build" / "test"
INST = BUILD / "inst"
DATA = INST / "dlssnr-amd"
INT4 = BUILD / "int4"
GOLDEN = ROOT / "linux" / "test" / "golden" / "rdna3"
DOCS = ROOT / "docs" / "ngx-verification"
INPUTS = DOCS / "310.8.0" / "single-frame-inputs"
FRAMES = {"1080p": (1920, 1080), "1440p": (2560, 1440), "4k": (3840, 2160)}
PNG_NAMES = {"1080p": "1920x1080", "1440p": "2560x1440", "4k": "3840x2160"}
PSNR_FLOOR_MARGIN, SSIM_FLOOR_MARGIN, CLOSE_TO_GOLDEN_DB = 0.15, 0.0005, 60.0


class Network:
    """One network as the runtime selects it: its codename and level, and the files it runs from."""
    def __init__(self, codename, level=None, folder=None, int4=None):
        self.codename, self.level, self.int4 = codename, level, int4   # int4: the folder of the int4 weights' tables
        self.small = codename.startswith("CC_SMALL_FP8")
        self.optimized = codename.endswith("_OPTIMIZED")
        self.name = folder or codename
        self.shaders = DATA / self.name / "shaders" if self.optimized else DATA / "shaders"
        self.pack = DATA / f"{codename}.bin"
        self.performance = level is not None and level >= 2
        self.docs = DOCS / ("310.9.16" if self.small else "310.8.0") / "single-frame-outputs"

    def env(self):
        e = {"DLSSNR_MODEL": self.codename}
        if self.level is not None:
            e["RUN_FRAME_LAYERS"] = str(self.level)
        return e

    def label(self):   # what the runtime logs when it runs this network and level (nr_ini_network.hpp layers_word)
        words = ["quality", "balanced", "performance", "ultra performance"]
        return f"(layers: {words[self.level]})" if self.int4 or (self.small and self.optimized) else f"network {self.codename} "

    def int4_env(self):   # what the runtime gives the graph for the int4 layers
        root = DATA / self.name
        e = {"NR_I4_DIR": str(root / "vit"), "NR_I4_WEIGHTS": str(DATA / f"{self.codename}_INT4.bin")}
        if (root / "swin").is_dir():
            e["NR_SWI4_DIR"] = str(root / "swin")
        if (root / "vit-sink").is_dir():
            e["NR_I4_DIR_SINK"] = str(root / "vit-sink")
            e["NR_I4_WEIGHTS_SINK"] = str(DATA / f"{self.codename}_INT4_SINK.bin")
        for line in (root / "settings.txt").read_text().splitlines():
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                e[k.strip()] = v.strip()
        return e


SILVER, SMALL = "CC_SILVER_AARDWOLD_OPTIMIZED", "CC_SMALL_FP8_OPTIMIZED"
NETWORKS = {n.name: n for n in (
    Network("CC_SMALL_FP8"), Network("CC_SILVER_AARDWOLD"),
    Network(SMALL, 0), Network(SMALL, 2, f"{SMALL}-performance"), Network(SMALL, 3, f"{SMALL}-ultra", int4=True),
    Network(SILVER, 0), Network(SILVER, 1, f"{SILVER}-balanced", int4=True),
    Network(SILVER, 2, f"{SILVER}-performance", int4=True), Network(SILVER, 3, f"{SILVER}-ultra", int4=True))}


def run(cmd, env=None, **kw):
    r = subprocess.run([str(c) for c in cmd], cwd=ROOT, capture_output=True, text=True,
                       env=dict(os.environ, **env) if env else None, **kw)
    if r.returncode:
        sys.exit(f"failed: {' '.join(map(str, cmd))}\n{r.stdout[-3000:]}{r.stderr}")
    return r.stdout


def host_defines():
    return run(["bash", "-c", 'source linux/build/arch/rdna3.sh; printf "%s\n" "${NR_PRODUCT_DEFINES[@]}"']).split()


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# ---- picture metrics (the same as docs/ngx-verification/NGX-VERIFICATION.md) --------------------
def _blur(z, sigma=1.5):
    r = int(3.5 * sigma + 0.5)
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    for axis in (0, 1):
        pad = [(r, r) if i == axis else (0, 0) for i in range(2)]
        zp = np.pad(z, pad, mode="reflect")
        z = sum(k[i] * np.take(zp, range(i, i + z.shape[axis]), axis=axis) for i in range(2 * r + 1))
    return z


def ssim(a, b):
    a, b, out = a.astype(np.float64), b.astype(np.float64), []
    c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    for c in range(3):
        x, y = a[..., c], b[..., c]
        mx, my = _blur(x), _blur(y)
        sxx, syy, sxy = _blur(x * x) - mx * mx, _blur(y * y) - my * my, _blur(x * y) - mx * my
        out.append((((2 * mx * my + c1) * (2 * sxy + c2)) / ((mx * mx + my * my + c1) * (sxx + syy + c2))).mean())
    return float(np.mean(out))


def psnr(a, b):
    m = ((a.astype(np.float64) - b.astype(np.float64)) ** 2).mean()
    return float("inf") if m == 0 else 10 * np.log10(255.0 ** 2 / m)


# ---- build ---------------------------------------------------------------------------------------
def build(models):
    """The host (with the int4 layers, as the package's plugin), the test programs and an installed tree."""
    BUILD.mkdir(parents=True, exist_ok=True)
    glslang = ROOT / "toolchain" / "glslang" / "bin" / "glslang"
    if not glslang.exists():
        sys.exit("no toolchain/glslang: run fetch_deps.sh")
    source = {}
    for name, old in (("CC_SILVER_AARDWOLD.bin", "dlssnr.bin"), ("CC_SMALL_FP8.bin", "dlssnr-small.bin")):
        found = next((models / f for f in (name, old) if (models / f).is_file()), None)
        if not found:
            sys.exit(f"{models} has no {name}: make it with extract_model.sh <nvngx_dlssnr.dll 310.9.16> <folder>")
        source[name] = found
    shutil.rmtree(INST, ignore_errors=True)
    DATA.mkdir(parents=True)
    run(["env", "NR_GPU=rdna3", "bash", "linux/build/build_int4.sh", INT4])
    for n in NETWORKS.values():
        if n.int4:
            shutil.copytree(INT4 / n.name, DATA / n.name)
        elif n.optimized:
            run([sys.executable, "linux/build/build_network.py", "rdna3", "--network", n.name, "--out", n.shaders])
    run([sys.executable, "linux/build/build_network.py", "rdna3", "--out", DATA / "shaders"])
    chain = BUILD / "gen"
    chain.mkdir(exist_ok=True)
    run([sys.executable, "linux/build/generate_device_chain.py", "toolchain/Vulkan-Headers", chain / "nr_device_chain_sizes.hpp"])
    cxx = ["g++", "-std=c++20", "-O1", "-w", "-DNR_INT4=1", "-Itoolchain/Vulkan-Headers/include", "-Ilinux/src",
           "-Ilinux/src/core", "-Ilinux/test", f"-I{chain}"] + host_defines()
    for unit in ("nr_runtime", "nr_native_plan"):
        run(cxx + ["-c", f"linux/src/core/{unit}.cpp", "-o", BUILD / f"{unit}.o"])
    runtime = [BUILD / "nr_runtime.o", BUILD / "nr_native_plan.o"]
    for test in ("run_frame", "run_memory"):
        run(cxx + [f"linux/test/{test}.cpp", *runtime, "-o", BUILD / test, "-lvulkan", "-lpthread"])
    run(cxx + ["linux/test/mkplan.cpp", BUILD / "nr_native_plan.o", "-o", BUILD / "mkplan"])
    run(cxx + ["linux/src/core/nr_graph.cpp", "-o", BUILD / "nr_graph", "-lvulkan", "-lpthread"])
    for test in ("e4m3_emul_test", "e4m3_round_test", "wmma_half_probe", "int4_pipelines"):
        run(cxx + [f"linux/test/{test}.cpp", "-o", BUILD / test, "-lvulkan"])
    for test in ("e4m3_emul_test", "e4m3_round_test", "wmma_half_probe"):
        run([glslang, "-V", "--target-env", "vulkan1.3", "-Ilinux/shaders/rdna3/include",
             f"linux/test/{test}.comp", "-o", BUILD / f"{test}.spv"])
    for test in ("e4m3_emul_test", "e4m3_round_test"):   # the FMA forms some pipelines take (NR_QUANT_FMA)
        run([glslang, "-V", "--target-env", "vulkan1.3", "-DNR_QUANT_FMA=3", "-Ilinux/shaders/rdna3/include",
             f"linux/test/{test}.comp", "-o", BUILD / f"{test}_fma.spv"])
    # the weights, as install.sh makes them
    for name, path in source.items():
        shutil.copyfile(path, DATA / name)
    for codename in (SILVER, SMALL):
        run([sys.executable, "linux/build/delta_weights.py", "apply", DATA / f"{codename[:-len('_OPTIMIZED')]}.bin",
             f"linux/data/{codename}/rdna3/{codename}.delta", DATA / f"{codename}.bin"])
        make = [INT4 / "dlssnr-int4-weights", "--network", codename]
        run(make + [DATA / f"{codename}.bin", DATA / f"{codename}-ultra", DATA / f"{codename}_INT4.bin"])
        if codename == SMALL:
            run(make + ["--sink", DATA / f"{codename}.bin", DATA / f"{codename}-ultra", DATA / f"{codename}_INT4_SINK.bin"])


# ---- the checks ----------------------------------------------------------------------------------
def check_quantiser():
    ok = True
    for test, spv in (("e4m3_emul_test", "e4m3_emul_test"), ("e4m3_emul_test", "e4m3_emul_test_fma"),
                      ("e4m3_round_test", "e4m3_round_test"), ("e4m3_round_test", "e4m3_round_test_fma"),
                      ("wmma_half_probe", "wmma_half_probe")):
        r = subprocess.run([str(BUILD / test), str(BUILD / f"{spv}.spv")], capture_output=True, text=True)
        print(("NR_QUANT_FMA=3: " if spv.endswith("_fma") else "") + r.stdout.strip() + ("" if r.returncode == 0 else "   FAIL"))
        ok = ok and r.returncode == 0
    return ok


def check_weights():
    tables = run(["bash", "-c", "source linux/build/arch/rdna3.sh; echo $NR_INT4_DATA"]).strip()
    ok = True
    for name, folder in ((SILVER, SILVER), (SMALL, SMALL), (f"{SILVER}_INT4", f"{SILVER}-balanced/{tables}"),
                         (f"{SMALL}_INT4", f"{SMALL}-ultra/{tables}"), (f"{SMALL}_INT4_SINK", f"{SMALL}-ultra/{tables}")):
        data_dir = ROOT / "linux" / "data" / folder
        if name in (SILVER, SMALL):
            data_dir /= "rdna3"
        want = (data_dir / f"{name}.bin.sha256").read_text().split()[0]
        got = sha256(DATA / f"{name}.bin")
        ok = ok and got == want
        print(f"weights: {name}.bin {'identical to the shipped SHA-256' if got == want else 'FAIL (' + got[:16] + ', want ' + want[:16] + ')'}")
    return ok


def check_pipelines(networks):
    ok = True
    for n in networks:
        if n.int4:
            r = subprocess.run([str(BUILD / "int4_pipelines"), str(n.shaders)], capture_output=True, text=True)
            last = (r.stdout.strip() or r.stderr.strip() or "no output").splitlines()[-1]
            print(f"{n.name}: {last}" + ("" if r.returncode == 0 else "   FAIL\n" + r.stdout + r.stderr))
            ok = ok and r.returncode == 0
    return ok


def check_memory():
    in_path = frame_input("1080p")
    r = subprocess.run([str(BUILD / "run_memory"), str(INST), str(in_path), *map(str, FRAMES["1080p"])], cwd=ROOT,
                       capture_output=True, text=True)
    print("\n".join(l for l in r.stdout.splitlines() if l.startswith("memory: ")) + r.stderr)
    return r.returncode == 0


def frame_input(name):
    w, h = FRAMES[name]
    path = BUILD / f"in_{name}.rgba8"
    if not path.exists():
        rgba = np.array(Image.open(INPUTS / f"{PNG_NAMES[name]}.png").convert("RGBA"))
        assert rgba.shape == (h, w, 4)
        rgba.tofile(path)
    return path


def run_frame(n, name, out_path, timed=0, env=None):
    w, h = FRAMES[name]
    out = run([BUILD / "run_frame", INST, frame_input(name), w, h, out_path] + ([timed] if timed else []),
              env=dict(n.env(), **(env or {})))
    if n.label() not in out or " requested " in out:   # it falls back to another network or level when a file is missing
        sys.exit(f"the runtime did not run {n.name}:\n" + "\n".join(l for l in out.splitlines() if "[nr]" in l))
    m = re.search(r"frame_ms ([0-9.]+)", out)
    return float(m.group(1)) if m else None


def check_frames(n, args, golden):
    verdicts, fresh, perf = {}, {}, {}
    for name, (w, h) in FRAMES.items():
        outs = []
        for i in range(2):
            o = BUILD / f"out_{n.name}_{name}_{i}.rgba8"
            ms = run_frame(n, name, o, timed=args.perf if i == 1 else 0)
            if ms is not None:
                perf[name] = ms
            outs.append(o.read_bytes())
        digest = hashlib.sha256(outs[0]).hexdigest()
        out = np.frombuffer(outs[0], np.uint8).reshape(h, w, 4)[..., :3]
        nv = np.array(Image.open(n.docs / f"{PNG_NAMES[name]}_nvidia.png").convert("RGB"))
        scores = {"sha256": digest, "psnr_nvidia": round(psnr(out, nv), 2), "ssim_nvidia": round(ssim(out, nv), 5)}
        fresh[name] = scores
        png = n.docs / f"{PNG_NAMES[name]}_dlssnr-amd-rdna3.png"
        if outs[0] != outs[1]:
            verdicts[name] = "FAIL (two runs differ)"
        elif args.update_golden:
            verdicts[name] = "recorded"
            if not n.optimized:
                Image.fromarray(out).save(png)
        elif name not in golden:
            verdicts[name] = "FAIL (no golden)"
        elif digest == golden[name]["sha256"]:
            verdicts[name] = "EXACT"
        else:
            floor_ok = (scores["psnr_nvidia"] >= golden[name]["psnr_nvidia"] - PSNR_FLOOR_MARGIN and
                        scores["ssim_nvidia"] >= golden[name]["ssim_nvidia"] - SSIM_FLOOR_MARGIN)
            db = None if n.optimized else psnr(out, np.array(Image.open(png).convert("RGB")))
            floors = f"floors {'ok' if floor_ok else 'broken'}"
            verdicts[name] = f"FAIL (not the golden, {floors})" if db is None else \
                f"CLOSE ({db:.1f} dB from golden)" if db >= CLOSE_TO_GOLDEN_DB and floor_ok else \
                f"FAIL ({db:.1f} dB from golden, {floors})"
        print(f"{name:>6}: PSNR {scores['psnr_nvidia']:.2f} dB  SSIM {scores['ssim_nvidia']:.5f} vs NVIDIA   {verdicts[name]}")
    return verdicts, fresh, perf


def check_engine_path(n, floor_db=45.0):
    """The engine path an upscaler host uses (the OptiScaler route): the frame as FP16 with sampled and storage
    usage and a motion image, so the network reads the caller's images in place through descriptor sets of its own.
    Those sets must bind the FP16 twins and alias views exactly as the kernels' own do (nrvk::Kernel::create); a set
    that does not makes the pre and post blocks read and write the wrong arena and the picture comes out as a colour
    cast (10 dB against the plain path). The plain path's 1080p output is the reference; a temporal blend with zero
    motion moves it by a few dB at most (50 dB when right)."""
    out = BUILD / f"out_{n.name}_engine.rgba8"
    env = {"RUN_FRAME_ENGINE": "1", "RUN_FRAME_TEMPORAL": str(n.shaders / "temporal")}
    run_frame(n, "1080p", out, env=env)
    got = np.fromfile(out, np.uint8).reshape(-1, 4)[:, :3]
    ref = np.fromfile(BUILD / f"out_{n.name}_1080p_1.rgba8", np.uint8).reshape(-1, 4)[:, :3]
    db = psnr(got, ref)
    print(f"engine path (in place, FP16): {db:.2f} dB against the plain path   {'ok' if db >= floor_db else 'FAIL (floor %.0f dB)' % floor_db}")
    return db >= floor_db


def graph(n, name, extra, env=None, both=False):
    """nr_graph on one of the frames, with the arguments and the environment the runtime gives it for this network."""
    w, h = FRAMES[name]
    plan = BUILD / f"plan_{'small' if n.small else 'silver'}_{name}.txt"
    plan.write_text(run([BUILD / "mkplan", w, h] + (["small"] if n.small else [])))
    blob = BUILD / f"in_{name}.f32"
    if not blob.exists():
        (np.fromfile(frame_input(name), np.uint8).reshape(-1, 4).astype(np.float32) / 255).tofile(blob)
    cmd = [BUILD / "nr_graph", "--plan", plan, "--model-pack", n.pack, "--spv-dir", n.shaders, "--host-boundary",
           "--source-width", w, "--source-height", h, "--in-image", blob] + extra
    if n.performance:
        cmd += ["--model-pack-variant", "performance"]
    e = dict(n.int4_env() if n.int4 else {}, **(env or {}))
    if both:
        r = subprocess.run([str(c) for c in cmd], cwd=ROOT, capture_output=True, text=True, env=dict(os.environ, **e))
        return r.stdout + r.stderr
    return run(cmd, env=e)


def layer_hashes(n):
    rows = []
    for line in graph(n, "1080p", ["--no-reuse", "--value-stats"]).splitlines():
        t = line.split()
        if len(t) > 8 and t[0].isdigit() and re.fullmatch(r"[0-9a-f]{1,16}", t[-1]):
            rows.append(f"{t[0]} {'twin' if 'twin' in line else 'arena'} {t[2]} {t[-1]}")
    return rows


def check_layers(rows, golden_rows):
    if not golden_rows:
        return "no golden layer hashes"
    gold = {tuple(r.split()[:2]): r.split() for r in golden_rows}
    changed = [r.split() for r in rows if gold.get(tuple(r.split()[:2]), [None] * 4)[3] != r.split()[3]]
    if not changed and len(rows) == len(golden_rows):
        return None
    if not changed:
        return f"{len(rows)} values, {len(golden_rows)} in the golden"
    first = changed[0]
    return f"{len(changed)} of {len(rows)} values changed; first: key {first[0]} ({first[1]}) produced by {first[2]}"


def profile(n, name):
    """Time of every kernel family in the network at one resolution (nr_graph --per-layer)."""
    keep, started = [], False
    for line in graph(n, name, ["--reuse", "--warmup", "3", "--repeats", "10", "--per-layer"]).splitlines():
        started = started or line.startswith("family/kernel")
        if started:
            keep.append(line)
        if started and line.startswith("sum of the dispatches"):
            break
    print("\n".join(keep))


def isa(n, name):
    """Instruction mix, peak VGPRs and spills of every pipeline (RADV_DEBUG=shaders + isa_stats.py)."""
    sys.path.insert(0, str(ROOT / "linux" / "test"))
    import isa_stats
    order = []
    for line in graph(n, name, ["--reuse", "--wiring"]).splitlines():
        t = line.split()
        if len(t) > 1 and re.fullmatch(r"b\d+l\d+", t[0]) and t[1] not in order:
            order.append(t[1])
    out = graph(n, name, ["--reuse"], env={"RADV_DEBUG": "shaders"}, both=True)
    print(isa_stats.render(isa_stats.stats(out, ["noisefield"] + order)))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--models", type=Path, required=True, help="the folder with CC_SILVER_AARDWOLD.bin and CC_SMALL_FP8.bin")
    ap.add_argument("--network", action="append", choices=list(NETWORKS), help="only this network (repeat for more; default all)")
    ap.add_argument("--update-golden", action="store_true")
    ap.add_argument("--perf", type=int, nargs="?", const=20, default=0, help="also time N passes per frame (default 20)")
    ap.add_argument("--tolerance", choices=["exact", "close"], default="exact")
    ap.add_argument("--skip-build", action="store_true")
    ap.add_argument("--isa", nargs="?", const="1080p", choices=list(FRAMES),
                    help="also print instruction mix, VGPRs and spills of every pipeline (default 1080p)")
    ap.add_argument("--profile", nargs="?", const="4k", choices=list(FRAMES), help="also print the time of every kernel (default 4k)")
    args = ap.parse_args()
    if not args.skip_build:
        build(args.models.resolve())
    networks = [NETWORKS[n] for n in args.network or NETWORKS]
    bad = [f"FAIL ({what})" for what, ok in (("quantiser", check_quantiser()), ("weights", check_weights()),
           ("int4 pipelines", check_pipelines(networks)), ("memory", check_memory())) if not ok]
    close, times = [], {}
    golden_file = GOLDEN / "frames.json"
    golden = json.loads(golden_file.read_text()) if golden_file.exists() else {}
    for n in networks:
        print(f"\n{n.name}")
        verdicts, fresh, perf = check_frames(n, args, golden.get(n.name, {}))
        times[n.name] = perf
        bad += [f"{n.name} {k}: {v}" for k, v in verdicts.items() if v.startswith("FAIL")]
        near = [f"{n.name} {k}: {v}" for k, v in verdicts.items() if v.startswith("CLOSE")]
        close += near
        if not check_engine_path(n):
            bad.append(f"{n.name} FAIL (engine path)")
        rows, layers_file = layer_hashes(n), GOLDEN / f"layers-{n.name}.txt"
        if args.update_golden:
            GOLDEN.mkdir(parents=True, exist_ok=True)
            golden[n.name] = fresh
            layers_file.write_text("\n".join(rows) + "\n")
            print(f"layers: {len(rows)} values recorded")
        else:
            note = check_layers(rows, layers_file.read_text().split("\n")[:-1] if layers_file.exists() else [])
            print("layers: " + (note or "identical"))
            if note and not near:
                bad.append(f"{n.name} FAIL (layers)")
        if args.profile:
            profile(n, args.profile)
        if args.isa:
            isa(n, args.isa)
    if args.perf:
        print(f"\n{'time per frame (network, wall)':<44}" + "".join(f"{k:>10}" for k in FRAMES))
        for name, perf in times.items():
            print(f"{name:<44}" + "".join(f"{perf[k]:>8.3f} ms" for k in FRAMES))
    if args.update_golden:
        golden_file.write_text(json.dumps({k: golden[k] for k in NETWORKS if k in golden}, indent=1) + "\n")
        print(f"\ngolden recorded in {GOLDEN}")
    if bad or (close and args.tolerance == "exact"):
        print("\nRESULT: FAIL\n  " + "\n  ".join(bad + close) +
              ("\n(rerun with --tolerance close to accept a reordered sum)" if close and not bad else ""))
        return 1
    print("\nRESULT: PASS" + (" (close)" if close else "" if args.update_golden else " (exact)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
