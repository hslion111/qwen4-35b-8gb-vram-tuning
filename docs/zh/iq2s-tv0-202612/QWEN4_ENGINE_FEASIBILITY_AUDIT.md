# Feasibility Audit: `kuchris/qwen4-engine` on `laptop-rpiu25oe-1` (`RTX 4060 8GB`)

- **Date**: 2026-12-30
- **Remote host**: `laptop-rpiu25oe-1` (`<TAILSCALE_HOST>`)
- **Hardware**: NVIDIA GeForce RTX 4060 Laptop GPU (`sm_89`, `8,188 MiB`) + Ryzen 9 7945HX + 64 GiB DDR5
- **Source inspected**: `D:\qwen4-engine\qwen4-engine-main` (`kuchris/qwen4-engine` `master.zip`, `144 KB`, `v2.1.0`)
- **Status**: **PAUSED AT TASK 1 GATE (No downloads started — awaiting explicit Go/No-Go on disk & model choice)**

---

## 1. Compatibility & Blocker Matrix

| Dimension | Verified Evidence | Impact |
|---|---|---|
| **1. OS / Native Windows Build** | **Linux-only POSIX C++20.** `dflash2.cuh`, `expert_cache.cuh`, `gguf.hpp`, `server.hpp` directly `#include <sys/mman.h>`, `<sys/socket.h>`, `<arpa/inet.h>`, `<unistd.h>`, `<fcntl.h>`. `Makefile` hardcodes Linux `nvcc` + `x86_64-conda-linux-gnu-g++`. No `CMakeLists.txt` or MSVC support. | Cannot build natively on Windows; requires **WSL2**. |
| **2. Compiler & CUDA Toolkit** | Windows PATH has no `git`/`cmake`/`ninja`/`nvcc`/`cl` (`CUDA` dir empty, `VS` has only `Installer`/`Shared`). WSL2 `Debian` has `gcc 14.2.0` + `git`, **no `nvcc`** (apt candidate is `12.4`, repo targets `12.8`). WSL2 `agents-box` has no `nvcc`/`gcc`/`cmake`. | Must install **CUDA 12.8 toolkit + g++ (~4–6 GB)** in WSL2. |
| **3. Quantized GGUF Support** | `src/quants.cuh`: `['IQ4_NL', 'IQ4_XS', 'Q4_K', 'Q5_K', 'Q6_K', 'Q8_0', 'Q8_1']`. `src/cpu_moe.hpp`: `['IQ4_XS', 'Q4_K', 'Q5_K', 'Q8_K']`. **NO `IQ2_S`, NO `IQ3_XXS`.** | **Cannot reuse** existing `IQ2_S` (`12.47 + 20.27 GiB`) or `IQ3_XXS.basalt` (`27.37 GiB`). |
| **4. Multi-Request Concurrency (`Task 3`)** | Strictly **single-request decode** (`decode_step_dflash2`, `decode_step_mtp`, no continuous/batched decode; only `MAX_PARKED_SESSIONS = 4` for sequential session switching in host RAM). | **Task 3 (`C=8/16/24/32`) is structurally unsupported.** |
| **5. Draft / N-gram Support** | Supports `--dflash2 <dir>` (`RadixArk/Qwen4-35B-A3B-Dflash2`, ~`0.8 GB` BF16) and built-in `--mtp K`; supports split GGUF mmap. | Must download `DFlash2` (~`0.8 GB`) if testing DFlash2 path. |
| **6. Disk Space vs Required Download** | **`UD-Q4_K_S` split GGUF = `34.18 GB`** (model trunk **`~22.7 GB`** + N-gram shard `~11.5 GB`). Even reusing existing `20.27 GiB` `Q8_0` N-gram table requires **`~22.7 GB` + `0.8 GB` (`DFlash2`) + `4–6 GB` (CUDA 12.8) ≈ `27.5–29.5 GB`**. | **Exceeds physical free space on BOTH `C:\` (`18.7 GB` free) and `D:\` (`23.6 GB` free)!** *(Note: WSL2 `agents-box` reports `54 GB` free internally, but its `.vhdx` grows on `C:\` — downloading 28 GB there would fill and crash `C:\`!)* |

---

## 2. Options & Recommended Decision

| Option | Action | Risk / Trade-off |
|---|---|---|
| **A. Stop here (`No-Go`, recommended)** | Do **not** download `UD-Q4_K_S` or expand disk. Keep `Basalt-Ada v0.11.0-ada.4` (`IQ2_S-MTP.basalt`: `16K 157.0`, `128K 134.4`, `C=16 159.29 tok/s`) as the sole production engine. | Zero disk risk. Even on `UD-Q4_K_S` (`~22.7 GB` trunk, ~2× `IQ2_S`), an 8 GB GPU holds far fewer hot experts than `IQ2_S` (`91.8%` hit rate), and `qwen4-engine` has **no multi-concurrency batching**. |
| **B. Free disk & test in WSL2 (`Go`)** | Delete an unused pack first (e.g., `C:\basalt_tmp\Qwen4-35B-A3B-GSQ-RCO-IQ2_S.basalt` `34.90 GiB` — superseded by `IQ2_S-MTP.basalt` — **frees `34.9 GB` on `C:\`**), install CUDA 12.8 in WSL2 `agents-box`, download `UD-Q4_K_S` trunk (`~22.7 GB`) + `DFlash2` (`0.8 GB`), and benchmark `16K / 128K` single-stream `seal2` vs `tq4` + `128K` NIAH. | Takes ~30–45 min and requires confirming deletion of the old non-MTP `IQ2_S.basalt` pack (`34.90 GiB`). Still cannot run `Task 3` (`C=8/16/24/32`). |
