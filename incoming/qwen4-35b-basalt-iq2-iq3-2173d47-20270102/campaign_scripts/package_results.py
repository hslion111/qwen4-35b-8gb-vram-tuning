"""Validate and package the completed Basalt Qwen4 campaign."""
import argparse
import csv
import datetime as dt
import hashlib
import json
import os
import shutil
import statistics
import zipfile


EXPECTED = {
    "iq2s": {
        "model": "Qwen4-35B-A3B IQ2_S + MTP",
        "tiers": ["16k", "32k", "64k", "128k"],
        "categories": ["code"],
    },
    "iq3": {
        "model": "Qwen4-35B-A3B IQ3_XXS",
        "tiers": ["16k", "64k", "128k", "256k", "512k", "1m"],
        "categories": ["code", "text", "agent", "conversation"],
    },
}


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def now():
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def validate_source(root):
    manifest_path = os.path.join(root, "manifest.json")
    if not os.path.isfile(manifest_path):
        raise RuntimeError("manifest.json is missing")
    manifest = load_json(manifest_path)
    status = load_json(os.path.join(root, "status.json"))
    if status.get("state") != "completed":
        raise RuntimeError(f"campaign state is not completed: {status.get('state')}")
    if status.get("failed_tiers"):
        raise RuntimeError(f"campaign has failed tiers: {status['failed_tiers']}")
    if len(status.get("completed_tiers", [])) != 10:
        raise RuntimeError("status.json does not contain 10 completed tiers")

    expected_arms = {
        f"{suite}_{tier}"
        for suite, family in EXPECTED.items()
        for tier in family["tiers"]
    }
    manifest_arms = {item["arm"] for item in manifest.get("tiers", [])}
    if manifest_arms != expected_arms:
        raise RuntimeError(
            f"manifest tier mismatch: missing={sorted(expected_arms - manifest_arms)}, "
            f"extra={sorted(manifest_arms - expected_arms)}"
        )

    listed = {item["path"]: item for item in manifest.get("files", [])}
    actual = {
        os.path.relpath(os.path.join(dirpath, name), root).replace("\\", "/")
        for dirpath, _, names in os.walk(root)
        for name in names
    }
    actual.discard("manifest.json")
    if set(listed) != actual:
        raise RuntimeError(
            f"manifest file set mismatch: missing={sorted(set(listed) - actual)}, "
            f"extra={sorted(actual - set(listed))}"
        )
    for relative, entry in sorted(listed.items()):
        path = os.path.join(root, *relative.split("/"))
        size = os.path.getsize(path)
        if size != entry.get("size_bytes"):
            raise RuntimeError(f"size mismatch for {relative}: {size} != {entry.get('size_bytes')}")
        if "sha256" not in entry:
            raise RuntimeError(f"manifest has no SHA-256 for {relative}")
        digest = sha256_file(path)
        if digest != entry["sha256"]:
            raise RuntimeError(f"SHA-256 mismatch for {relative}: {digest} != {entry['sha256']}")

    tier_results = {}
    for manifest_tier in manifest["tiers"]:
        arm = manifest_tier["arm"]
        suite, tier = arm.split("_", 1)
        family = EXPECTED[suite]
        result = load_json(os.path.join(root, f"{arm}.json"))
        tier_results[arm] = result
        max_context = int(result["max_ctx"])
        categories = result.get("categories", [])
        if categories != family["categories"]:
            raise RuntimeError(f"{arm}: category mismatch {categories}")
        if result.get("passed_5x") is not True or result.get("error"):
            raise RuntimeError(f"{arm}: passed_5x/error check failed")
        if int(result.get("overflow_cumulative_tokens", 0)) <= 5 * max_context:
            raise RuntimeError(f"{arm}: cumulative overflow did not exceed 5x")
        telemetry = result.get("telemetry", {})
        if telemetry.get("error_1450") is not False:
            raise RuntimeError(f"{arm}: error 1450 check failed or missing")
        baseline = result.get("baseline", {})
        overflow = result.get("overflow_5x", [])
        if set(baseline) != set(categories):
            raise RuntimeError(f"{arm}: baseline categories incomplete")
        if any("error" in baseline[category] for category in categories):
            raise RuntimeError(f"{arm}: baseline contains an error")
        if not overflow or any("error" in request for request in overflow):
            raise RuntimeError(f"{arm}: overflow contains an error or is empty")
        for category, row in baseline.items():
            raw_relative = "requests/" + arm + "/" + os.path.basename(row["raw_file"])
            if raw_relative not in listed:
                raise RuntimeError(f"{arm}: baseline raw response not in manifest: {raw_relative}")
        for row in overflow:
            raw_relative = "requests/" + arm + "/" + os.path.basename(row["raw_file"])
            if raw_relative not in listed:
                raise RuntimeError(f"{arm}: overflow raw response not in manifest: {raw_relative}")

    return manifest, status, tier_results


def category_overflow(result, category):
    rows = [
        row
        for row in result["overflow_5x"]
        if row.get("category") == category and "error" not in row
    ]
    decodes = [float(row.get("dec", 0)) for row in rows if float(row.get("dec", 0)) > 0]
    prefills = [float(row.get("pp", 0)) for row in rows if float(row.get("pp", 0)) > 0]
    if not rows:
        return {
            "rounds": 0,
            "dec_p50": 0.0,
            "pp_p50": 0.0,
            "recall_min_pct": 0.0,
        }
    return {
        "rounds": len(rows),
        "dec_p50": round(statistics.median(decodes), 2) if decodes else 0.0,
        "pp_p50": round(statistics.median(prefills), 1) if prefills else 0.0,
        "recall_min_pct": min(float(row.get("recall_pct", 0)) for row in rows),
    }


def build_summary(root, manifest, status, tier_results):
    tiers = []
    csv_rows = []
    for suite, family in EXPECTED.items():
        for tier in family["tiers"]:
            arm = f"{suite}_{tier}"
            result = tier_results[arm]
            telemetry = result.get("telemetry", {})
            tier_summary = {
                "arm": arm,
                "suite": suite,
                "model": family["model"],
                "tier": tier,
                "max_context": result["max_ctx"],
                "max_context_label": tier.upper(),
                "categories": result["categories"],
                "passed_5x": result["passed_5x"],
                "overflow_ratio": result.get("overflow_ratio"),
                "overflow_cumulative_tokens": result.get("overflow_cumulative_tokens"),
                "overflow_stats": result.get("overflow_stats", {}),
                "vram_peak_mib": telemetry.get("vram_peak"),
                "vram_min_free_mib": telemetry.get("min_free"),
                "error_1450": telemetry.get("error_1450"),
                "baseline": result["baseline"],
                "overflow_by_category": {
                    category: category_overflow(result, category)
                    for category in result["categories"]
                },
            }
            tiers.append(tier_summary)

            for category in result["categories"]:
                baseline = result["baseline"][category]
                csv_rows.append(
                    {
                        "suite": suite,
                        "model": family["model"],
                        "tier": tier.upper(),
                        "max_context": result["max_ctx"],
                        "category": category,
                        "phase": "baseline",
                        "round": "",
                        "prompt_n": baseline.get("prompt_n"),
                        "pred_n": baseline.get("pred_n"),
                        "decode_tok_s": baseline.get("dec"),
                        "prefill_tok_s": baseline.get("pp"),
                        "ttft_s": baseline.get("ttft_s"),
                        "recall_pct": baseline.get("recall_pct"),
                        "cumulative_tokens": "",
                        "overflow_ratio": "",
                        "tier_passed_5x": result["passed_5x"],
                        "tier_overflow_ratio": result.get("overflow_ratio"),
                        "vram_cur_mib": baseline.get("telemetry_snapshot", {}).get("vram_cur"),
                        "vram_peak_mib": telemetry.get("vram_peak"),
                        "min_free_mib": telemetry.get("min_free"),
                        "error_1450": telemetry.get("error_1450"),
                    }
                )
            for row in result["overflow_5x"]:
                csv_rows.append(
                    {
                        "suite": suite,
                        "model": family["model"],
                        "tier": tier.upper(),
                        "max_context": result["max_ctx"],
                        "category": row.get("category"),
                        "phase": "overflow",
                        "round": row.get("round"),
                        "prompt_n": row.get("prompt_n"),
                        "pred_n": row.get("pred_n"),
                        "decode_tok_s": row.get("dec"),
                        "prefill_tok_s": row.get("pp"),
                        "ttft_s": row.get("ttft_s"),
                        "recall_pct": row.get("recall_pct"),
                        "cumulative_tokens": row.get("cum_tokens"),
                        "overflow_ratio": row.get("overflow_ratio"),
                        "tier_passed_5x": result["passed_5x"],
                        "tier_overflow_ratio": result.get("overflow_ratio"),
                        "vram_cur_mib": row.get("telemetry_snapshot", {}).get("vram_cur"),
                        "vram_peak_mib": telemetry.get("vram_peak"),
                        "min_free_mib": telemetry.get("min_free"),
                        "error_1450": telemetry.get("error_1450"),
                    }
                )
    return {
        "schema_version": 1,
        "generated_at": now(),
        "campaign_id": manifest["campaign_id"],
        "campaign_state": status["state"],
        "completed_tiers": len(status["completed_tiers"]),
        "failed_tiers": len(status["failed_tiers"]),
        "basalt_commit": status.get("basalt_commit"),
        "basalt_binary_sha256": status.get("basalt_binary_sha256"),
        "source_manifest_sha256": sha256_file(os.path.join(root, "manifest.json")),
        "strictly_verified": {
            "tiers": 10,
            "manifest_files": len(manifest["files"]),
            "all_passed_5x": all(item["passed_5x"] for item in tiers),
            "all_error_1450_false": all(item["error_1450"] is False for item in tiers),
        },
        "tiers": tiers,
    }, csv_rows


def make_readme(summary, status, manifest_source_hash, scripts):
    preflight = summary["preflight"]
    lines = [
        "# Qwen4-35B-A3B Basalt IQ2/IQ3 8GB Campaign",
        "",
        "本目录是已完成并通过严格校验的隔离交付物，等待确认后再决定是否合并。",
        "",
        "## 验证结果",
        "",
        f"- 档位：`{summary['completed_tiers']}/10` 完成，`{summary['completed_tiers']}/10` 严格通过 `>5x`。",
        f"- 失败档位：`{summary['failed_tiers']}`。",
        f"- Basalt 提交：`{summary['basalt_commit']}`。",
        f"- Basalt 二进制 SHA-256：`{summary['basalt_binary_sha256']}`。",
        f"- 原始 manifest 文件：`{summary['strictly_verified']['manifest_files']}` 个，全部路径、大小和 SHA-256 通过校验。",
        "- 所有档位均无请求错误，且日志中的 WDDM error 1450 检查为 false。",
        "",
        "## 配置",
        "",
        "- KV：`nvfp4`；`prefill=4096`；`suffix-draft=2`；`pool-workers=14`；`expert-cache=5200`。",
        "- `vram-segment-mib=64`；`ram-reserve-mib=512`；`release-vram-commit=true`；`conversation-cache-mib=0`。",
        "- `max-running=1`；`adapt-swaps=16`；`adapt-every=4`；GDN dtype `fp8`。",
        "- IQ2_S：VRAM reserve 512 MiB，MTP，`spec=10`，PLE `direct`。",
        "- IQ3_XXS：VRAM reserve 384 MiB，内建 DFlash2，`spec=8`；PLE 在 16K–256K 为 `direct`，512K/1M 为 `ram`。",
        f"- 远端 GPU：`{preflight.get('gpu', {}).get('name')}`，总显存 `{preflight.get('gpu', {}).get('memory_total_mib')} MiB`。",
        "",
        "## 测试方法",
        "",
        "- 每档先以约 88% 窗口长度的独立 prompt 做基线，随后轮换类别发送带唯一 tag 的新 prompt。",
        "- 溢出阶段累计每个响应的 `prompt_n + pred_n`，累计值严格超过 `5 × max_context` 后才判定通过。",
        "- 双针分别放在长上下文的约 25% 和 75% 位置；召回率以输出正文、reasoning 和 tool calls 中命中的针数计算。",
        "- 每个请求保留完整响应、输出指标、生成参数、prompt SHA-256、工具定义哈希和原始 HTTP 状态；长 prompt 本体未落盘。",
        "- GPU/CPU/功耗遥测约每 250 ms 采样一次；每次请求后增量写入档位 JSON。",
        "",
        "## 基线结果与溢出汇总",
        "",
        "| 模型 | 档位 | 类别 | 基线 prompt | 基线 decode | 基线 prefill | 基线召回 | 溢出次数 | 溢出 decode p50 | 溢出 prefill p50 | 溢出最低召回 | 总体倍率 | 5× |",
        "|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for tier in summary["tiers"]:
        for category in tier["categories"]:
            baseline = tier["baseline"][category]
            overflow = tier["overflow_by_category"][category]
            lines.append(
                f"| {tier['model']} | {tier['tier'].upper()} | {category} | "
                f"{baseline['prompt_n']:,} | {baseline['dec']:.2f} | {baseline['pp']:.1f} | "
                f"{baseline['recall_pct']:.0f}% | {overflow['rounds']} | "
                f"{overflow['dec_p50']:.2f} | {overflow['pp_p50']:.1f} | "
                f"{overflow['recall_min_pct']:.0f}% | {tier['overflow_ratio']:.2f}× | "
                f"{'通过' if tier['passed_5x'] else '失败'} |"
            )
    lines.extend(
        [
            "",
            "## 目录",
            "",
            "- `manifest.json`：远端原始 manifest，列出全部基准数据文件的路径、大小和 SHA-256。",
            "- `summary.json`：机器可读的结构化汇总。",
            "- `summary.csv`：逐基线请求和逐溢出请求的长表。",
            "- `iq*_*.json`、`cfg_iq*_*.json`、`requests/`：档位指标、运行配置和逐请求响应。",
            "- `telemetry_*.csv`、`*_stdout.log`、`*_stderr.log`、`status.json`、`events.jsonl`：遥测、日志和任务状态。",
            "- `campaign_scripts/`：实际使用的测试、启动、计划任务和打包校验脚本。",
            "- `package_verification.json`：源数据与生成脚本的校验记录。",
            "",
            "## 脚本 SHA-256",
            "",
        ]
    )
    for name, digest in scripts.items():
        lines.append(f"- `{name}`：`{digest}`")
    lines.extend(
        [
            "",
            "## 边界",
            "",
            "该目录位于 `incoming/` 隔离路径，未修改仓库其他文件，未提交 git，也未创建分支。",
            "",
        ]
    )
    return "\n".join(lines)


def zip_directory(root, archive_path):
    with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for dirpath, _, names in os.walk(root):
            for name in sorted(names):
                path = os.path.join(dirpath, name)
                if os.path.abspath(path) == os.path.abspath(archive_path):
                    continue
                relative = os.path.relpath(path, root)
                archive.write(path, relative)
    with zipfile.ZipFile(archive_path, "r") as archive:
        bad = archive.testzip()
        if bad:
            raise RuntimeError(f"ZIP CRC check failed for {bad}")
        names = archive.namelist()
    return len(names), sha256_file(archive_path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True)
    parser.add_argument("--destination", required=True)
    parser.add_argument("--scripts", required=True)
    args = parser.parse_args()
    source = os.path.abspath(args.source)
    destination = os.path.abspath(args.destination)
    scripts_dir = os.path.abspath(args.scripts)
    incoming_root = os.path.dirname(destination)
    if os.path.exists(destination):
        raise RuntimeError(f"isolation destination already exists: {destination}")

    manifest, status, tier_results = validate_source(source)
    summary, csv_rows = build_summary(source, manifest, status, tier_results)
    preflight = load_json(os.path.join(source, "preflight.json"))
    summary["preflight"] = preflight
    manifest_source_hash = sha256_file(os.path.join(source, "manifest.json"))

    script_names = [
        "run_campaign.py",
        "launch.ps1",
        "register_task.ps1",
        "package_results.py",
    ]
    scripts = {
        name: sha256_file(os.path.join(scripts_dir, name))
        for name in script_names
    }
    for name in script_names:
        if not os.path.isfile(os.path.join(scripts_dir, name)):
            raise RuntimeError(f"missing campaign script: {name}")

    os.makedirs(incoming_root, exist_ok=True)
    shutil.copytree(source, destination)
    script_destination = os.path.join(destination, "campaign_scripts")
    os.makedirs(script_destination)
    for name in script_names:
        shutil.copy2(os.path.join(scripts_dir, name), os.path.join(script_destination, name))

    summary["source_manifest_sha256"] = manifest_source_hash
    summary["scripts"] = scripts
    with open(os.path.join(destination, "summary.json"), "w", encoding="utf-8") as handle:
        json.dump(summary, handle, ensure_ascii=False, indent=2)
    csv_fields = list(csv_rows[0])
    with open(
        os.path.join(destination, "summary.csv"),
        "w",
        encoding="utf-8-sig",
        newline="",
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=csv_fields)
        writer.writeheader()
        writer.writerows(csv_rows)
    readme = make_readme(summary, status, manifest_source_hash, scripts)
    with open(os.path.join(destination, "README.md"), "w", encoding="utf-8") as handle:
        handle.write(readme)

    verification = {
        "schema_version": 1,
        "verified_at": now(),
        "source": source,
        "destination": destination,
        "source_manifest_sha256": manifest_source_hash,
        "source_manifest_files_verified": len(manifest["files"]),
        "tiers_strictly_verified": 10,
        "all_passed_5x": True,
        "all_error_1450_false": True,
        "scripts": scripts,
        "generated_files": {
            "README.md": sha256_file(os.path.join(destination, "README.md")),
            "summary.json": sha256_file(os.path.join(destination, "summary.json")),
            "summary.csv": sha256_file(os.path.join(destination, "summary.csv")),
        },
        "archive": {
            "filename": os.path.basename(destination) + ".zip",
            "sha256": None,
            "member_count": None,
        },
    }
    with open(
        os.path.join(destination, "package_verification.json"),
        "w",
        encoding="utf-8",
    ) as handle:
        json.dump(verification, handle, ensure_ascii=False, indent=2)

    archive_name = os.path.basename(destination) + ".zip"
    archive_path = os.path.join(destination, archive_name)
    member_count, archive_sha = zip_directory(destination, archive_path)
    verification["archive"]["sha256"] = archive_sha
    verification["archive"]["member_count"] = member_count
    with open(
        os.path.join(destination, "package_verification.json"),
        "w",
        encoding="utf-8",
    ) as handle:
        json.dump(verification, handle, ensure_ascii=False, indent=2)

    for entry in manifest["files"]:
        relative = entry["path"]
        copied = os.path.join(destination, *relative.split("/"))
        if os.path.getsize(copied) != entry["size_bytes"] or sha256_file(copied) != entry["sha256"]:
            raise RuntimeError(f"copied source file failed verification: {relative}")
    for name in script_names:
        copied = os.path.join(script_destination, name)
        if sha256_file(copied) != scripts[name]:
            raise RuntimeError(f"copied script failed verification: {name}")

    print(
        json.dumps(
            {
                "destination": destination,
                "archive": archive_path,
                "archive_sha256": archive_sha,
                "archive_members": member_count,
                "verified_source_files": len(manifest["files"]),
                "verified_tiers": 10,
                "archive_verification": verification["archive"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
