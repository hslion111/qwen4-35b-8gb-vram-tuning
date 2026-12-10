"""Repack a Strata Q8_0 MTP runtime directory (`mtp-rt-q8`) into true Q4_0 (`mtp-rt-q4-fixed`).

Quantizes `token_embd.weight`, `output.weight`, and all 256 routed experts (`experts.bin`)
from Q8_0 to Q4_0 while keeping the 22 small projection/norm tensors unchanged, and copies
Strata's `draft_vocab.bin` subset into the target directory.

Usage:
    python scripts/repack_mtp_q4.py <src_mtp_rt_q8> <dst_mtp_rt_q4> --strata-ctl <strata_control_dir>
"""

import argparse
import os
import shutil
import sys
from pathlib import Path

import numpy as np


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src", type=Path, help="Path to source mtp-rt-q8 directory")
    ap.add_argument("dst", type=Path, help="Path to output mtp-rt-q4-fixed directory")
    ap.add_argument(
        "--strata-ctl",
        type=Path,
        default=Path(os.environ.get("STRATA_CONTROL_DIR", "<STRATA_CONTROL_DIR>")),
        help="Path to Strata control directory (e.g. .../Strata/components/control/0.1.75.2)",
    )
    ap.add_argument(
        "--draft-vocab",
        type=Path,
        default=None,
        help="Optional path to draft_vocab.bin (defaults to <strata-ctl>/data/draft_vocab.bin)",
    )
    args = ap.parse_args()

    tools_dir = args.strata_ctl / "tools"
    if not tools_dir.is_dir():
        raise SystemExit(f"Strata tools directory not found: {tools_dir} (pass --strata-ctl <dir>)")

    sys.path.insert(0, str(tools_dir))
    from _paths import gguf_lib  # noqa: E402

    gguf = gguf_lib()
    Q = gguf.GGMLQuantizationType

    src: Path = args.src
    dst: Path = args.dst
    dst.mkdir(parents=True, exist_ok=True)

    # 1. Repack dense.bin: quantize token_embd.weight and output.weight from Q8_0 -> Q4_0
    dense_raw = (src / "dense.bin").read_bytes()
    out_lines: list[str] = []
    off = 0
    with open(dst / "dense.bin", "wb") as out_f:
        for line in (src / "dense.txt").read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            name, kind, rows_s, cols_s, src_off_s, src_len_s = line.split()
            rows, cols, src_off, src_len = int(rows_s), int(cols_s), int(src_off_s), int(src_len_s)
            chunk = dense_raw[src_off : src_off + src_len]
            if name in ("token_embd.weight", "output.weight"):
                assert kind == "q8_0", f"Expected q8_0 for {name}, got {kind}"
                arr_u8 = np.frombuffer(chunk, dtype=np.uint8)
                f32 = gguf.quants.dequantize(arr_u8, Q.Q8_0).astype(np.float32)
                chunk = gguf.quants.quantize(np.ascontiguousarray(f32), Q.Q4_0).tobytes()
                kind = "q4_0"
            pad = (-off) % 256
            if pad:
                out_f.write(b"\0" * pad)
                off += pad
            out_f.write(chunk)
            out_lines.append(f"{name} {kind} {rows} {cols} {off} {len(chunk)}")
            off += len(chunk)

    (dst / "dense.txt").write_text("\n".join(out_lines) + "\n", encoding="utf-8")
    print(f"dense.bin written: {off} B ({len(out_lines)} tensors)")

    # 2. Repack experts.bin: Q8_0 -> Q4_0
    ne, h, ff = 256, 2048, 512
    src_blob = 3342336
    exp_raw = np.fromfile(src / "experts.bin", dtype=np.uint8).reshape(ne, src_blob)
    dst_blob = 3 * h * ff * 18 // 32  # 1,769,472 B
    with open(dst / "experts.bin", "wb") as f:
        for e in range(ne):
            f32 = gguf.quants.dequantize(exp_raw[e], Q.Q8_0).astype(np.float32)
            q4 = gguf.quants.quantize(np.ascontiguousarray(f32), Q.Q4_0).tobytes()
            assert len(q4) == dst_blob, f"expert {e}: {len(q4)} != {dst_blob}"
            f.write(q4)

    (dst / "experts.txt").write_text(
        f"format native\ngu_type {int(Q.Q4_0)}\nd_type {int(Q.Q4_0)}\n"
        f"n_expert {ne}\nn_embd {h}\nn_ff {ff}\nblob_bytes {dst_blob}\n",
        encoding="utf-8",
    )

    draft_vocab = args.draft_vocab or (args.strata_ctl / "data" / "draft_vocab.bin")
    if draft_vocab.is_file():
        shutil.copy2(draft_vocab, dst / "draft_vocab.bin")
    else:
        print(f"WARNING: draft_vocab.bin not found at {draft_vocab}; copy it manually.")

    print(f"experts.bin written: {ne * dst_blob} B (Q4_0)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
