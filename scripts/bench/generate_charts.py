import csv
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "benchmarks" / "raw"
CHARTS = ROOT / "charts"
CHARTS.mkdir(parents=True, exist_ok=True)


def load_csv(name):
    with (RAW / name).open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def gen_fig1():
    labels = [
        "Strata 16线程 CCD争抢",
        "Balanced.strata 默认 (PCIe墙)",
        "q4lite + 环境变量 + STRP",
        "Compact.strata Q2 32K",
        "llama.cpp 128K (-ncmoe 35)",
        "llama.cpp 32K (-ncmoe 32+MTP)",
        "Strata 128K 主力 (w8+c1600)",
        "Strata 32K + Q8_0 MTP (spec 3)",
    ]
    values = [11.0, 16.6, 25.1, 46.8, 47.6, 52.0, 75.9, 92.1]
    colors = ["#c0392b", "#7f8c8d", "#95a5a6", "#7f8c8d", "#e67e22", "#d35400", "#2980b9", "#16a085"]

    fig, ax = plt.subplots(figsize=(10, 5.2), dpi=160)
    bars = ax.barh(labels, values, color=colors, height=0.62)
    ax.axvspan(51, 61, color="#eaf2f8", alpha=0.8, zorder=0, label="去水分物理底盘 (51~61 tok/s)")
    for bar, v in zip(bars, values):
        ax.text(v + 1.2, bar.get_y() + bar.get_height() / 2, f"{v:.1f} tok/s", va="center", fontsize=9, fontweight="bold")
    ax.set_xlim(0, 108)
    ax.set_xlabel("Decode 吞吐量 (tok/s)")
    ax.set_title("Fig 1. RTX 4060 Laptop (8GB) + 7945HX 跑 Qwen4-35B-A3B 速度演进路径")
    ax.legend(loc="lower right")
    ax.grid(axis="x", linestyle="--", alpha=0.4)
    plt.tight_layout()
    plt.savefig(CHARTS / "fig1_evolution_bottlenecks.png")
    plt.close()


def gen_fig2():
    strata_rows = load_csv("qwen4_strata_ctx_bench.csv")
    nt_rows = load_csv("qwen4_strata_nothink_512k_bench.csv")
    llama_rows = load_csv("qwen4_matrix_bench.csv")

    def extract(rows, cfg):
        sub = [r for r in rows if r["config"] == cfg]
        sub.sort(key=lambda r: int(r["prompt_n"]))
        return [int(r["prompt_n"]) / 1024.0 for r in sub], [float(r["predicted_tps"]) for r in sub], [float(r["prompt_tps"]) for r in sub]

    x32, d32, p32 = extract(strata_rows, "Strata_32K_MTP_c1600_spec3")
    x128, d128, p128 = extract(strata_rows, "Strata_128K_w8_c1600")
    x256, d256, p256 = extract(strata_rows, "Strata_256K_w8_c1600")
    x128_nt, d128_nt, p128_nt = extract(nt_rows, "Strata_128K_w8_c1600")
    x512, d512, p512 = extract(nt_rows, "Strata_512K_yarn_c200")

    lx, ld, lp = [], [], []
    for cfg, tname in [("128k_opt_ncmoe35", "single_32k"), ("128k_opt_ncmoe35", "single_64k"), ("128k_opt_ncmoe35", "single_128k"), ("256k_ncmoe36_np1", "single_256k")]:
        for r in llama_rows:
            if r["config"] == cfg and r["test_name"] == tname:
                lx.append(int(r["prompt_n"]) / 1024.0)
                ld.append(float(r["predicted_tps"]))
                lp.append(float(r["prompt_tps"]))

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.8), dpi=160)
    for ax in (ax1, ax2):
        ax.set_xscale("log", base=2)
        ax.set_xticks([2, 8, 16, 32, 64, 128, 256])
        ax.set_xticklabels(["2K", "8K", "16K", "32K", "64K", "128K", "256K"])
        ax.grid(True, linestyle="--", alpha=0.4)

    ax1.plot(x32, d32, "o-", label="Strata 32K + Q8_0 MTP", color="#16a085")
    ax1.plot(x128, d128, "s-", label="Strata 128K (c1600)", color="#2980b9")
    ax1.plot(x256, d256, "^-", label="Strata 256K (c1600)", color="#8e44ad")
    ax1.plot(x128_nt, d128_nt, "--", label="Strata 128K (Think Off)", color="#3498db")
    ax1.plot(lx, ld, "x-", label="llama.cpp 128K/256K", color="#e67e22")
    ax1.plot(x512, d512, "X", markersize=9, label="Strata 512K YaRN (c200)", color="#c0392b")
    ax1.set_title("(a) Decode 随上下文变化曲线")
    ax1.set_xlabel("Prompt 上下文长度 (cache_n = 0)")
    ax1.set_ylabel("Decode 速度 (tok/s)")
    ax1.set_ylim(15, 100)
    ax1.legend(fontsize=7.5)

    ax2.plot(x32, p32, "o-", label="Strata 32K + Q8_0 MTP", color="#16a085")
    ax2.plot(x128, p128, "s-", label="Strata 128K (c1600)", color="#2980b9")
    ax2.plot(x256, p256, "^-", label="Strata 256K (c1600)", color="#8e44ad")
    ax2.plot(lx, lp, "x-", label="llama.cpp 128K/256K", color="#e67e22")
    ax2.plot(x512, p512, "X", markersize=9, label="Strata 512K YaRN (c200)", color="#c0392b")
    ax2.set_title("(b) Prefill 爬坡与稳态对比")
    ax2.set_xlabel("Prompt 上下文长度 (cache_n = 0)")
    ax2.set_ylabel("Prefill 速度 (tok/s)")
    ax2.legend(fontsize=7.5)

    fig.suptitle("Fig 2. 上下文分位压测对比 (2K → 250K 全量实算，含 512K YaRN 换页点)", fontsize=11, fontweight="bold")
    plt.tight_layout()
    plt.savefig(CHARTS / "fig2_context_scaling_comparison.png")
    plt.close()


def gen_fig3():
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 4.5), dpi=160)
    v_labels = ["Strata 128K\n(c1600)", "Strata 256K\n(c1600)", "Strata 32K\n(MTP c1600)", "llama.cpp\n128K (-ncmoe 35)", "Strata 512K\nYaRN (c200)"]
    v_vals = [7510, 7480, 7598, 7667, 7893]
    v_cols = ["#27ae60", "#27ae60", "#2ecc71", "#f39c12", "#c0392b"]
    ax1.barh(v_labels, v_vals, color=v_cols, height=0.55)
    ax1.axvline(7680, color="#c0392b", linestyle="--", linewidth=1.5, label="WDDM 经验红线 (7,680 MiB)")
    for i, v in enumerate(v_vals):
        ax1.text(v + 30, i, f"{v}", va="center", fontsize=8.5)
    ax1.set_xlim(6500, 8250)
    ax1.set_xlabel("峰值显存占用 (MiB)")
    ax1.set_title("(a) 8GB 显存占用与 WDDM 换页红线")
    ax1.legend(fontsize=8)
    ax1.grid(axis="x", linestyle="--", alpha=0.4)

    t_labels = ["w8\n(单CCD)", "w12\n(跨CCD)", "w16\n(17抢16核)", "128K无MTP\n(c1600)", "128K+MTP\n(c1200)", "128K+MTP\n(c1000)"]
    t_vals = [67.0, 62.9, 11.0, 63.8, 58.7, 60.2]
    t_cols = ["#2ecc71", "#3498db", "#c0392b", "#2980b9", "#e67e22", "#d35400"]
    bars = ax2.bar(t_labels, t_vals, color=t_cols, width=0.55)
    for b, v in zip(bars, t_vals):
        ax2.text(b.get_x() + b.get_width() / 2, v + 1.5, f"{v:.1f}", ha="center", fontsize=8.5)
    ax2.set_ylim(0, 82)
    ax2.set_ylabel("Decode 速度 (tok/s)")
    ax2.set_title("(b) 7945HX 线程争抢与 128K MTP 显存博弈")
    ax2.grid(axis="y", linestyle="--", alpha=0.4)

    fig.suptitle("Fig 3. 硬件边界实测：Windows WDDM 红线、双 CCD 争抢与 MTP 缓存折损", fontsize=11, fontweight="bold")
    plt.tight_layout()
    plt.savefig(CHARTS / "fig3_hardware_boundaries.png")
    plt.close()


def gen_fig4():
    pi_rows = load_csv("local_pi_results.csv")
    gw_rows = load_csv("dsh_prod_gateway_results-20261208.csv")
    hb = json.loads((RAW / "hard_bench_qwen4_iq4xs_128k.json").read_text(encoding="utf-8-sig"))

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 4.6), dpi=160)
    l_labels = ["128K Think Off (满窗)", "128K 低接受率 (5.1%)", "高熵中文散文 (Off)", "生产网关 P50 (17项)", "HardBench-16 均值", "本地 pi 编程 P50", "32K MTP 合成峰值", "HardBench-16 单题峰值"]
    l_vals = [57.3, 61.2, 61.7, 69.1, float(hb["avg_decode_tps"]), 85.65, 92.1, float(hb["max_decode_tps"])]
    l_cols = ["#95a5a6", "#7f8c8d", "#e67e22", "#3498db", "#2980b9", "#16a085", "#2ecc71", "#1abc9c"]
    ax1.barh(l_labels, l_vals, color=l_cols, height=0.58)
    ax1.axvline(55, color="#c0392b", linestyle="--", label="P50 验收线 (55 tok/s)")
    for i, v in enumerate(l_vals):
        ax1.text(v + 1.2, i, f"{v:.1f}", va="center", fontsize=8.5)
    ax1.set_xlim(0, 118)
    ax1.set_xlabel("Decode 速度 (tok/s)")
    ax1.set_title("(a) 合成峰值 vs 真实生产负载去水分对照")
    ax1.legend(fontsize=8)
    ax1.grid(axis="x", linestyle="--", alpha=0.4)

    rx = [f"{r['round']}\n({int(r['ctx_tokens'])/1000:.1f}K)" for r in pi_rows]
    ry = [float(r["decode_tps"]) for r in pi_rows]
    ax2.plot(rx, ry, "o-", color="#2980b9", linewidth=2)
    ax2.axhline(55, color="#c0392b", linestyle="--", linewidth=1, label="P50 门槛 (55)")
    for x, y in zip(rx, ry):
        ax2.text(x, y + 2.2, f"{y:.1f}", ha="center", fontsize=8.5)
    ax2.set_ylim(45, 108)
    ax2.set_ylabel("Decode 速度 (tok/s)")
    ax2.set_title("(b) 本地 pi 编程 5 轮 61K 长会话稳定性")
    ax2.legend(fontsize=8)
    ax2.grid(True, linestyle="--", alpha=0.4)

    fig.suptitle("Fig 4. 生产级验收实测：去水分底盘与 61K 连续长会话", fontsize=11, fontweight="bold")
    plt.tight_layout()
    plt.savefig(CHARTS / "fig4_production_acceptance_reality.png")
    plt.close()


if __name__ == "__main__":
    gen_fig1()
    gen_fig2()
    gen_fig3()
    gen_fig4()
    print("Generated 4 charts in", CHARTS)
