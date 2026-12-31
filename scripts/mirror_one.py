#!/usr/bin/env python3
"""Stream one Hugging Face file in <=1.8 GiB chunks into a GitHub Release with full SHA-256 verification."""
import argparse
import hashlib
import json
import math
import os
import sys
import time
from pathlib import Path
from urllib.parse import quote

import requests

API_BASE = "https://api.github.com"
UPLOAD_BASE = "https://uploads.github.com"
BUF_SIZE = 4 * 1024 * 1024  # 4 MiB streaming buffer


def gh_headers(token: str, content_type: str | None = None) -> dict:
    h = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "minimax-h3-mirror",
    }
    if content_type:
        h["Content-Type"] = content_type
    return h


def list_release_assets(repo: str, release_id: int, token: str) -> dict[str, dict]:
    assets: dict[str, dict] = {}
    page = 1
    while True:
        r = requests.get(
            f"{API_BASE}/repos/{repo}/releases/{release_id}/assets",
            headers=gh_headers(token),
            params={"per_page": 100, "page": page},
            timeout=60,
        )
        r.raise_for_status()
        batch = r.json()
        if not batch:
            break
        for a in batch:
            assets[a["name"]] = a
        if len(batch) < 100:
            break
        page += 1
    return assets


def delete_asset(repo: str, asset_id: int, token: str) -> None:
    r = requests.delete(
        f"{API_BASE}/repos/{repo}/releases/assets/{asset_id}",
        headers=gh_headers(token),
        timeout=60,
    )
    if r.status_code not in (204, 404):
        r.raise_for_status()


def upload_asset(repo: str, release_id: int, token: str, local_path: Path, asset_name: str, content_type: str) -> dict:
    size = local_path.stat().st_size
    for attempt in range(1, 6):
        existing = list_release_assets(repo, release_id, token).get(asset_name)
        if existing:
            if existing.get("state") == "uploaded" and int(existing.get("size", -1)) == size and not asset_name.endswith(".meta.json"):
                print(f"  [skip-upload] {asset_name} already uploaded ({size:,} B)")
                return existing
            print(f"  [cleanup] deleting existing asset {asset_name} (id={existing['id']}, state={existing.get('state')}, size={existing.get('size')})")
            delete_asset(repo, existing["id"], token)

        url = f"{UPLOAD_BASE}/repos/{repo}/releases/{release_id}/assets?name={quote(asset_name)}"
        headers = gh_headers(token, content_type=content_type)
        headers["Content-Length"] = str(size)
        t0 = time.time()
        try:
            with open(local_path, "rb") as fh:
                r = requests.post(url, headers=headers, data=fh, timeout=(30, 1200))
            if r.status_code in (200, 201):
                data = r.json()
                if data.get("state") == "uploaded" and int(data.get("size", -1)) == size:
                    dt = max(0.01, time.time() - t0)
                    print(f"  [uploaded] {asset_name} ({size / (1024**2):.1f} MiB in {dt:.1f}s = {(size / (1024**2)) / dt:.1f} MiB/s)")
                    return data
                print(f"  [warn] asset returned incomplete state={data.get('state')} size={data.get('size')} vs {size}")
            else:
                print(f"  [warn] upload attempt {attempt} HTTP {r.status_code}: {r.text[:300]}")
        except Exception as exc:
            print(f"  [warn] upload attempt {attempt} error: {exc}")
        time.sleep(min(30, 3 * attempt))
    raise RuntimeError(f"Failed to upload asset {asset_name} after 5 attempts")


def download_range_to_file(url: str, start: int, end_inclusive: int, dest: Path) -> tuple[int, str]:
    expected_len = end_inclusive - start + 1
    written = 0
    part_hasher = hashlib.sha256()
    if dest.exists():
        dest.unlink()

    t0 = time.time()
    for attempt in range(1, 10):
        cur_start = start + written
        if cur_start > end_inclusive:
            break
        headers = {
            "User-Agent": "minimax-h3-mirror/1.0",
            "Range": f"bytes={cur_start}-{end_inclusive}",
        }
        hf_tok = os.environ.get("HF_TOKEN")
        if hf_tok:
            headers["Authorization"] = f"Bearer {hf_tok}"

        try:
            with requests.get(url, headers=headers, stream=True, allow_redirects=True, timeout=(30, 120)) as r:
                if r.status_code == 206:
                    cr = r.headers.get("Content-Range", "")
                    if not cr.startswith(f"bytes {cur_start}-"):
                        raise RuntimeError(f"Unexpected Content-Range '{cr}' for cur_start={cur_start}")
                elif r.status_code == 200 and cur_start == 0:
                    # Server ignored Range on small file; reset if needed
                    pass
                else:
                    raise RuntimeError(f"HTTP {r.status_code} for Range {cur_start}-{end_inclusive}: {r.text[:200]}")

                mode = "ab" if written > 0 else "wb"
                with open(dest, mode) as out:
                    for chunk in r.iter_content(chunk_size=BUF_SIZE):
                        if not chunk:
                            continue
                        remaining = expected_len - written
                        if len(chunk) > remaining:
                            chunk = chunk[:remaining]
                        out.write(chunk)
                        part_hasher.update(chunk)
                        written += len(chunk)
                        if written >= expected_len:
                            break
            if written == expected_len:
                dt = max(0.01, time.time() - t0)
                print(f"  [downloaded] {dest.name} ({written / (1024**2):.1f} MiB in {dt:.1f}s = {(written / (1024**2)) / dt:.1f} MiB/s)")
                return written, part_hasher.hexdigest()
        except Exception as exc:
            print(f"  [warn] download attempt {attempt} at offset {written}/{expected_len}: {exc}")
            time.sleep(min(30, 2 * attempt))

    raise RuntimeError(f"Incomplete download for {dest.name}: got {written} of {expected_len} bytes")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--catalog", required=True)
    parser.add_argument("--id", required=True)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--release-id", type=int, required=True)
    args = parser.parse_args()

    token = os.environ["GITHUB_TOKEN"]
    catalog = json.loads(Path(args.catalog).read_text(encoding="utf-8"))
    chunk_size = int(catalog["chunk_size_bytes"])
    entry = next((f for f in catalog["files"] if f["id"] == args.id), None)
    if not entry:
        raise SystemExit(f"Unknown file id: {args.id}")

    filename = entry["filename"]
    expected_size = int(entry["expected_size"])
    expected_sha256 = (entry.get("expected_sha256") or "").lower().strip()
    src_url = f"https://huggingface.co/{entry['source_repo']}/resolve/main/{entry['source_path']}"
    meta_name = f"{filename}.meta.json"

    # Fast skip if meta + all parts already match on release
    existing_assets = list_release_assets(args.repo, args.release_id, token)
    if meta_name in existing_assets and existing_assets[meta_name].get("state") == "uploaded":
        meta_url = existing_assets[meta_name]["browser_download_url"]
        try:
            old_meta = requests.get(meta_url, timeout=30).json()
            if (
                old_meta.get("size") == expected_size
                and (not expected_sha256 or old_meta.get("sha256") == expected_sha256)
                and all(
                    p["name"] in existing_assets
                    and existing_assets[p["name"]].get("state") == "uploaded"
                    and int(existing_assets[p["name"]].get("size", -1)) == int(p["size"])
                    for p in old_meta.get("parts", [])
                )
            ):
                print(f"[already-mirrored] {filename} ({len(old_meta['parts'])} part(s), sha256={old_meta['sha256'][:16]}...)")
                return
        except Exception as exc:
            print(f"[info] existing meta check failed ({exc}); re-mirroring {filename}")

    n_parts = 1 if expected_size <= chunk_size else math.ceil(expected_size / chunk_size)
    print(f"=== Mirroring {filename} ({expected_size:,} B = {expected_size / (1024**3):.2f} GiB) in {n_parts} part(s) ===")

    tmp_dir = Path("/tmp/h3_mirror")
    tmp_dir.mkdir(parents=True, exist_ok=True)

    full_hasher = hashlib.sha256()
    parts_meta = []
    total_bytes = 0

    for idx in range(n_parts):
        start = idx * chunk_size
        end = min(expected_size - 1, start + chunk_size - 1)
        part_name = filename if n_parts == 1 else f"{filename}.part{idx:03d}"
        part_path = tmp_dir / part_name
        print(f"Part {idx + 1}/{n_parts}: {part_name} (bytes {start:,}..{end:,})")

        got_len, part_sha = download_range_to_file(src_url, start, end, part_path)
        assert got_len == (end - start + 1), f"Part size mismatch: {got_len} vs {end - start + 1}"

        # Stream part into full_hasher to compute whole-file SHA-256 without doubling RAM
        with open(part_path, "rb") as fh:
            while True:
                buf = fh.read(BUF_SIZE)
                if not buf:
                    break
                full_hasher.update(buf)

        uploaded = upload_asset(
            args.repo,
            args.release_id,
            token,
            part_path,
            part_name,
            "application/octet-stream",
        )
        parts_meta.append({
            "name": part_name,
            "size": got_len,
            "sha256": part_sha,
            "download_url": uploaded["browser_download_url"],
        })
        total_bytes += got_len
        part_path.unlink(missing_ok=True)

    full_sha256 = full_hasher.hexdigest()
    assert total_bytes == expected_size, f"Total size mismatch for {filename}: {total_bytes} != {expected_size}"
    if expected_sha256:
        assert full_sha256 == expected_sha256, (
            f"SHA-256 mismatch for {filename}! Got {full_sha256}, expected {expected_sha256}"
        )
    print(f"VERIFIED {filename}: size={total_bytes:,} B | sha256={full_sha256}")

    meta_obj = {
        "id": entry["id"],
        "filename": filename,
        "target_subdir": entry["target_subdir"],
        "source_repo": entry["source_repo"],
        "source_path": entry["source_path"],
        "size": total_bytes,
        "sha256": full_sha256,
        "parts": parts_meta,
    }
    meta_path = tmp_dir / meta_name
    meta_path.write_text(json.dumps(meta_obj, indent=2) + "\n", encoding="utf-8")
    upload_asset(args.repo, args.release_id, token, meta_path, meta_name, "application/json")
    meta_path.unlink(missing_ok=True)
    print(f"DONE {filename}!")


if __name__ == "__main__":
    main()
