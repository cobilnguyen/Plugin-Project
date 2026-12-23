"""Compiles each Fuse's GPU kernel as Metal, the way Resolve does on Apple Silicon, to catch
Metal-only errors (such as a variable named `half`) before trying the Fuse in Resolve.

The DCTL names are mapped to Metal with stand-in macros, so this is close to Resolve's own
build but not identical. The probe and KartaVR's Fuse, which both work in Resolve, are
compiled too as a check on the stand-ins.

Run from the project folder: .venv/bin/python tests/phase3/test_metal.py
Needs swiftc (Xcode command line tools); the plugin doesn't.
"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests"))
import temp_cache  # noqa: E402  (a temporary folder, not the user's cache)

TOOL_SRC = ROOT / "tests/phase3/tools/metal_compile.swift"
CACHE = Path(temp_cache.FOLDER)
TOOL = CACHE / "metal_compile"
KARTA = Path.home() / ("Library/Application Support/Blackmagic Design/DaVinci Resolve/Fusion/"
                       "Fuses/Kartaverse/KartaVR/Warp/kvrReframe360Ultra.fuse")

FUSES = [  # (file, params variable, kernel variable, works in Resolve already)
    (ROOT / "tests/phase3/probe/DropReframerProbe.fuse", "ProbeParams", "ProbeKernel", True),
    (KARTA, "KartaVRReframe360Params", "KartaVRReframe360Kernel", True),
    (ROOT / "Program/resolve/DropReframer.fuse", "DRParams", "DRKernel", False),
    (ROOT / "tests/phase3/load_probe/DropLoadProbe.fuse", "ProbeParams", "ProbeKernel", False),
]

PRELUDE = r"""
#include <metal_stdlib>
using namespace metal;
#define __DEVICE__ static inline
#define __KERNEL__ kernel
#define __CONSTANTREF__ constant
#define __TEXTURE2D__ texture2d<float>
#define __TEXTURE2D_WRITE__ texture2d<float, access::write>
#define DEFINE_KERNEL_ITERATORS_XY(a, b) int a = (int)gid.x; int b = (int)gid.y
#define _sinf sin
#define _cosf cos
#define _atan2f atan2
#define _acosf acos
#define _sqrtf sqrt
#define _floor floor
#define _fminf fmin
#define _fmaxf fmax
#define _fabs fabs
#define _mix mix
#define M_PI M_PI_F
#define to_float2 float2
#define to_float3 float3
#define make_float3 float3
#define to_float4 float4
static inline float3 to_float3_s(float s) { return float3(s); }
static inline float4 _tex2DVec4(texture2d<float> t, float u, float v) {
    constexpr sampler s(filter::linear, address::repeat, coord::normalized);
    return t.sample(s, float2(u, v));
}
static inline void _tex2DVec4Write(texture2d<float, access::write> t, int x, int y, float4 c) {
    t.write(c, uint2(x, y));
}
"""


def block(text, name):
    m = re.search(name + r"\s*=\s*\[\[(.*?)\]\]", text, re.S)
    if not m:
        raise ValueError(f"{name} not found")
    return m.group(1)


def metal_source(path, params, kernel):
    text = path.read_text()
    src = block(text, kernel)
    # Give the kernel its thread position and buffer/texture slots, as Resolve's build does.
    src = re.sub(r"__KERNEL__\s+void\s+(\w+)\s*\((.*?)\)",
                 lambda m: f"__KERNEL__ void {m.group(1)}({slots(m.group(2))}, uint2 gid [[thread_position_in_grid]])",
                 src, count=1, flags=re.S)
    return PRELUDE + f"struct {params} {{{block(text, params)}}};\n" + src


def slots(args):
    out, b, t = [], 0, 0
    for a in args.split(","):
        a = a.strip()
        if "__TEXTURE2D" in a:
            out.append(f"{a} [[texture({t})]]")
            t += 1
        else:
            out.append(f"{a} [[buffer({b})]]")
            b += 1
    return ", ".join(out)


def main():
    if not TOOL.exists() or TOOL.stat().st_mtime < TOOL_SRC.stat().st_mtime:
        CACHE.mkdir(parents=True, exist_ok=True)
        subprocess.run(["swiftc", "-O", str(TOOL_SRC), "-o", str(TOOL)], check=True)
    failed = 0
    for path, params, kernel, known_good in FUSES:
        if not path.exists():
            print(f"skip {path.name}: not found")
            continue
        out = CACHE / f"{path.stem}.metal"
        out.write_text(metal_source(path, params, kernel))
        r = subprocess.run([str(TOOL), str(out)], capture_output=True, text=True)
        ok = r.returncode == 0
        label = "control" if known_good else "ours"
        print(f"{'ok  ' if ok else 'FAIL'} {path.name} ({label})")
        if not ok:
            failed += 1
            print("\n".join(r.stdout.strip().splitlines()[:15]))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
