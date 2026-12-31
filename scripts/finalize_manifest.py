#!/usr/bin/env python3
"""Verify all mirrored assets on the GitHub Release and publish unified manifest.json."""
import argparse
import json
import os
from pathlib import Path
from urllib.parse import quote

import requests

API_BASE = "https://api.github.com"
UPLOAD_BASE = "https://uploads.github.com"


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


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--catalog", required=True)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--release-id", type=int, required=True)
    parser.add_argument("--out", default="manifest.json")
    args = parser.parse_args()

    token = os.environ["GITHUB_TOKEN"]
    catalog = json.loads(Path(args.catalog).read_text(encoding="utf-8"))
    assets = list_release_assets(args.repo, args.release_id, token)

    manifest_files: dict[str, dict] = {}
    total_bytes = 0
    total_parts = 0

    for entry in catalog["files"]:
        fn = entry["filename"]
        meta_name = f"{fn}.meta.json"
        if meta_name not in assets or assets[meta_name].get("state") != "uploaded":
            raise RuntimeError(f"Missing uploaded metadata asset: {meta_name}")
        meta = requests.get(assets[meta_name]["browser_download_url"], timeout=60).json()

        assert meta["size"] == entry["expected_size"], f"Size mismatch for {fn}"
        if entry.get("expected_sha256"):
            assert meta["sha256"] == entry["expected_sha256"], f"SHA-256 mismatch for {fn}"

        sum_parts = 0
        for p in meta["parts"]:
            pname = p["name"]
            if pname not in assets:
                raise RuntimeError(f"Missing release asset: {pname}")
            a = assets[pname]
            assert a.get("state") == "uploaded", f"Asset not uploaded: {pname}"
            assert int(a.get("size", -1)) == int(p["size"]), f"Asset size mismatch: {pname}"
            sum_parts += int(p["size"])
            total_parts += 1
        assert sum_parts == int(meta["size"]), f"Parts sum mismatch for {fn}: {sum_parts} != {meta['size']}"

        manifest_files[fn] = meta
        total_bytes += int(meta["size"])
        print(f"OK  {fn} | {meta['size'] / (1024**3):.2f} GiB | {len(meta['parts'])} part(s) | sha256={meta['sha256'][:16]}...")

    manifest = {
        "repo": args.repo,
        "release_tag": catalog["release_tag"],
        "chunk_size_bytes": catalog["chunk_size_bytes"],
        "total_bytes": total_bytes,
        "total_binary_assets": total_parts,
        "files": manifest_files,
    }
    out_path = Path(args.out)
    out_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    # Upload manifest.json to release (replace if exists)
    if "manifest.json" in assets:
        requests.delete(
            f"{API_BASE}/repos/{args.repo}/releases/assets/{assets['manifest.json']['id']}",
            headers=gh_headers(token),
            timeout=60,
        )
    data = out_path.read_bytes()
    headers = gh_headers(token, content_type="application/json")
    headers["Content-Length"] = str(len(data))
    r = requests.post(
        f"{UPLOAD_BASE}/repos/{args.repo}/releases/{args.release_id}/assets?name={quote('manifest.json')}",
        headers=headers,
        data=data,
        timeout=120,
    )
    r.raise_for_status()
    print(f"\nMANIFEST VERIFIED & PUBLISHED: {len(manifest_files)} files, {total_parts} binary assets, {total_bytes / (1024**3):.2f} GiB total!")


if __name__ == "__main__":
    main()
