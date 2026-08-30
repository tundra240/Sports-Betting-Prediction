#!/usr/bin/env python3
"""Verify the CuPy/CUDA stack works: allocates a large array on the GPU,
multiplies and reduces it, and cross-checks the result against NumPy.

Requires the `gpu` extra: `uv sync --extra gpu`.

Usage:
    uv run python scripts/gpu_smoke_test.py
"""

from __future__ import annotations

import sys

import numpy as np

N = 20_000_000


def main() -> int:
    try:
        import cupy as cp
    except ImportError:
        print(
            "cupy is not installed. Run `uv sync --extra gpu` on a machine "
            "with an NVIDIA GPU and a CUDA 12.x-compatible driver.",
            file=sys.stderr,
        )
        return 1

    device = cp.cuda.Device(0)
    props = cp.cuda.runtime.getDeviceProperties(device.id)
    free_bytes, total_bytes = device.mem_info

    print(f"Device:      {props['name'].decode()}")
    print(f"VRAM total:  {total_bytes / 1024**3:.2f} GiB")
    print(f"VRAM free:   {free_bytes / 1024**3:.2f} GiB")

    rng = cp.random.default_rng(seed=0)
    a = rng.standard_normal(N, dtype=cp.float32)
    b = rng.standard_normal(N, dtype=cp.float32)

    start = cp.cuda.Event()
    end = cp.cuda.Event()
    start.record()
    result_gpu = float(cp.sum(a * b))
    end.record()
    end.synchronize()
    elapsed_ms = cp.cuda.get_elapsed_time(start, end)

    a_host = cp.asnumpy(a)
    b_host = cp.asnumpy(b)
    result_cpu = float(np.sum(a_host * b_host))

    print(f"N:           {N:,}")
    print(f"GPU result:  {result_gpu:.4f}")
    print(f"CPU result:  {result_cpu:.4f}")
    print(f"Device time: {elapsed_ms:.3f} ms")

    if not np.isclose(result_gpu, result_cpu, rtol=1e-3):
        print("FAIL: GPU and CPU results diverge beyond tolerance.", file=sys.stderr)
        return 1

    print("PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
