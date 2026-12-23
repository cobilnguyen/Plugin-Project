"""Checks the DropReframer kernel against KartaVR's Reframe360 Ultra, outside Resolve.

Both kernels are cut out of their .fuse files and compiled as C++ with stand-ins for the GPU
functions; the texture read returns the source position instead of a colour. For the same
view, every output pixel must sample the same source position. The rotation comes from the
Fuse's own Lua (DR_rotation), so the Lua-to-kernel path is covered too.

Run from the project folder: .venv/bin/python tests/phase3/test_kernel.py
Needs clang++ (Xcode command line tools) and /opt/homebrew/bin/lua; the plugin needs neither.
"""
import math
import random
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OURS = ROOT / "Program" / "resolve" / "DropReframer.fuse"
KARTA = Path.home() / ("Library/Application Support/Blackmagic Design/DaVinci Resolve/Fusion/"
                       "Fuses/Kartaverse/KartaVR/Warp/kvrReframe360Ultra.fuse")
LUA = "/opt/homebrew/bin/lua"
SRC_W, SRC_H = 4320, 2160
TOL_PX = 0.05  # allowed difference, in source pixels

PRELUDE = r"""
#include <cmath>
#include <cstdio>
#define __DEVICE__ static
#define __TEXTURE2D__ int
#define M_PI_F 3.14159265358979f
struct float2 { float x, y; };
struct float3 { float x, y, z; };
struct float4 { float x, y, z, w; };
static float2 to_float2(float a, float b) { return {a, b}; }
static float3 to_float3(float a, float b, float c) { return {a, b, c}; }
static float3 make_float3(float a, float b, float c) { return {a, b, c}; }
static float3 to_float3_s(float s) { return {s, s, s}; }
static float4 to_float4(float a, float b, float c, float d) { return {a, b, c, d}; }
static float2 operator/(float2 a, float2 b) { return {a.x / b.x, a.y / b.y}; }
static float2 operator*(float2 a, float s) { return {a.x * s, a.y * s}; }
static float2& operator/=(float2& a, float s) { a.x /= s; a.y /= s; return a; }
static float length(float2 a) { return std::sqrt(a.x * a.x + a.y * a.y); }
static float length(float3 a) { return std::sqrt(a.x * a.x + a.y * a.y + a.z * a.z); }
static float2 normalize(float2 a) { float l = length(a); return {a.x / l, a.y / l}; }
static float3 normalize(float3 a) { float l = length(a); return {a.x / l, a.y / l, a.z / l}; }
#define _sinf std::sin
#define _cosf std::cos
#define _atan2f std::atan2
#define _acosf std::acos
#define _sqrtf std::sqrt
#define _floor std::floor
#define _fminf std::fmin
#define _fmaxf std::fmax
#define _fabs std::fabs
static float _mix(float a, float b, float t) { return a + (b - a) * t; }
static float4 _tex2DVec4(int, float u, float v) { return {u, v, 0.0f, 1.0f}; }
"""

MAIN = r"""
int main() {
    float aspect, fov, tiny, rect, yawk, pitchk, rollk, m[9];
    int n;
    while (std::scanf("%f %f %f %f %f %f %f %d", &aspect, &fov, &tiny, &rect,
                      &yawk, &pitchk, &rollk, &n) == 8) {
        for (int i = 0; i < 9; i++) std::scanf("%f", &m[i]);
        for (int j = 0; j < n; j++) for (int i = 0; i < n; i++) {
            float u = (i + 0.5f) / n, v = (j + 0.5f) / n;
            float4 k = Reframe360(0, to_float2(u, v), aspect, pitchk, yawk, rollk, fov, tiny, rect, 0);
            float2 o = dr_map(u, v, aspect, fov, tiny, rect, m[0], m[1], m[2], m[3], m[4], m[5], m[6], m[7], m[8]);
            std::printf("%.7f %.7f %.7f %.7f\n", k.x, k.y, o.x, o.y);
        }
    }
}
"""


def device_code(path, kernel_var):
    text = path.read_text()
    m = re.search(kernel_var + r"\s*=\s*\[\[(.*?)\]\]", text, re.S)
    if not m:
        sys.exit(f"{kernel_var} not found in {path}")
    return m.group(1).split("__KERNEL__")[0]


def lua_rotations(views):
    script = 'FuRegisterClass=function() end CT_Tool=0 dofile("Program/resolve/DropReframer.fuse")\n'
    for yaw, pitch, roll in views:
        script += f'print(table.concat(DR_rotation({yaw!r},{pitch!r},{roll!r}), " "))\n'
    out = subprocess.run([LUA, "-"], input=script, text=True, capture_output=True, cwd=ROOT, check=True)
    return [line.split() for line in out.stdout.splitlines()]


def main():
    if not KARTA.exists():
        sys.exit(f"KartaVR's Fuse not found: {KARTA}")
    rng = random.Random(3)
    cases = []
    fixed = [(0, 0, 0), (90, 0, 0), (180, 0, 0), (-135, 30, 0), (45, -60, 20), (10, 89, -170)]
    views = fixed + [(rng.uniform(-360, 360), rng.uniform(-90, 90), rng.uniform(-180, 180)) for _ in range(30)]
    projections = [(0, 1), (1, 0), (0, 0), (0.5, 0.5), (0.3, 0.8)]  # (tiny, rect)
    for idx, view in enumerate(views):
        aspect = [16 / 9, 9 / 16, 2.0, 1.0][idx % 4]
        fov = [1.0, 0.5, 1.7, 0.2, 1.0][idx % 5]
        tiny, rect = projections[idx % len(projections)]
        cases.append((view, aspect, fov, tiny, rect))
    mats = lua_rotations([c[0] for c in cases])

    with tempfile.TemporaryDirectory() as tmp:
        cpp = Path(tmp) / "k.cpp"
        exe = Path(tmp) / "k"
        cpp.write_text(PRELUDE + device_code(KARTA, "KartaVRReframe360Kernel")
                       + device_code(OURS, "DRKernel") + MAIN)
        build = subprocess.run(["clang++", "-std=c++17", "-O1", "-w", str(cpp), "-o", str(exe)],
                               capture_output=True, text=True)
        if build.returncode:
            print(build.stderr[-3000:])
            sys.exit("compile failed")

        n = 41
        lines = []
        for (view, aspect, fov, tiny, rect), m in zip(cases, mats):
            yaw, pitch, roll = view
            r = math.pi / 180
            lines.append(f"{aspect} {fov} {tiny} {rect} {(yaw - 90) * r} {-pitch * r} {-roll * r} {n} "
                         + " ".join(m))
        out = subprocess.run([str(exe)], input="\n".join(lines) + "\n", text=True,
                             capture_output=True, check=True).stdout.split("\n")

    worst, skipped, row, failures = 0.0, 0, 0, 0
    for view, aspect, fov, tiny, rect in cases:
        case_worst = 0.0
        for _ in range(n * n):
            ku, kv, ou, ov = map(float, out[row].split())
            row += 1
            if any(math.isnan(x) for x in (ku, kv)):
                skipped += 1  # KartaVR gives NaN at the exact image centre (normalize of a zero vector)
                continue
            du = abs(ku - ou) % 1.0
            du = min(du, 1.0 - du) * SRC_W
            dv = abs(kv - ov)
            if dv > 0.5:  # KartaVR wraps v = 1 (straight up) to 0; same point
                dv = 1.0 - dv
            case_worst = max(case_worst, du, dv * SRC_H)
        worst = max(worst, case_worst)
        if case_worst > TOL_PX:
            failures += 1
            print(f"FAIL view {tuple(round(x, 2) for x in view)} aspect {aspect:.3f} fov {fov} "
                  f"tiny {tiny} rect {rect}: {case_worst:.3f} px")
    print(f"{len(cases)} views x {n * n} pixels: worst difference {worst:.4f} source px "
          f"(limit {TOL_PX}), {skipped} centre pixels skipped, {failures} failed")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
