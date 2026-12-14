"""Write latest.json for the Tauri updater from the signed bundles of a release.

usage: python packaging/updater_manifest.py <folder> <owner/repo> <tag>
Looks for *.sig next to each update package; writes <folder>/latest.json when any is found.
"""
import datetime as dt
import json
import sys
from pathlib import Path

# Update package suffix → updater platform key. macOS runners build Apple Silicon.
PLATFORMS = {"_x64-setup.exe": "windows-x86_64", ".app.tar.gz": "darwin-aarch64", ".AppImage": "linux-x86_64"}


def main(folder, repo, tag):
    folder = Path(folder)
    platforms = {}
    for sig in sorted(folder.rglob("*.sig")):
        package = sig.with_suffix("")
        key = next((v for k, v in PLATFORMS.items() if package.name.endswith(k)), None)
        if not key or not package.is_file():
            continue
        if key in platforms:
            sys.exit(f"two update packages for {key}")
        url = f"https://github.com/{repo}/releases/download/{tag}/{package.name}"
        platforms[key] = {"signature": sig.read_text(encoding="utf-8").strip(), "url": url}
    if not platforms:
        print("no signed update packages; latest.json not written")
        return
    manifest = {"version": tag.removeprefix("v"), "notes": f"https://github.com/{repo}/releases/tag/{tag}",
                "pub_date": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
                "platforms": platforms}
    (folder / "latest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print("latest.json:", ", ".join(sorted(platforms)))


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*sys.argv[1:])
