#!/usr/bin/env python3
"""Import selected, officially signed CachyOS EAC packages for ErgenOS."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import urllib.request


REPOSITORY = "https://build.cachyos.org/repo/x86_64/cachyos"
CACHYOS_FINGERPRINT = "882DCFE48E2051D48E2562ABF3B607488DB35A47"
BASE_PACKAGES = (
    "cachyos-eac-signing-key",
    "linux-cachyos-eac",
    "systemd-boot-cachyos-signed",
    "cachyos-eac-grub-hook",
)
OPTIONAL_PACKAGES = {
    "nvidia-open": "linux-cachyos-eac-nvidia-open",
    "nvidia-580xx": "linux-cachyos-eac-nvidia-580xx",
    "r8125": "linux-cachyos-eac-r8125",
    "zfs": "linux-cachyos-eac-zfs",
}


def run(*arguments: str, **kwargs) -> subprocess.CompletedProcess:
    return subprocess.run(arguments, check=True, text=True, **kwargs)


def download(url: str, destination: Path) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": "ErgenOS-EAC-import/1"})
    temporary = destination.with_name(destination.name + ".part")
    try:
        with urllib.request.urlopen(request) as response, temporary.open("wb") as output:
            shutil.copyfileobj(response, output)
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        while chunk := source.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def parse_description(path: Path) -> dict[str, list[str]]:
    fields: dict[str, list[str]] = {}
    blocks = path.read_text().strip().split("\n\n")
    for block in blocks:
        key, *values = block.splitlines()
        fields[key.strip("%")] = values
    return fields


def verify_signature(gpg_home: Path, signature: Path, payload: Path) -> None:
    result = run(
        "gpg", "--batch", "--no-autostart", "--no-auto-key-retrieve",
        "--homedir", str(gpg_home), "--status-fd", "1", "--verify",
        str(signature), str(payload), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )
    marker = f"[GNUPG:] VALIDSIG {CACHYOS_FINGERPRINT} "
    if marker not in result.stdout:
        raise SystemExit(f"Unexpected signer for {payload.name}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Download and authenticate only the CachyOS packages needed by ErgenOS EAC"
    )
    parser.add_argument("destination", type=Path)
    for option in OPTIONAL_PACKAGES:
        parser.add_argument(f"--with-{option}", action="store_true")
    arguments = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    key = root / "keys" / "cachyos.gpg"
    if not key.is_file():
        raise SystemExit(f"Missing pinned CachyOS public key: {key}")
    for command in ("bsdtar", "gpg"):
        if shutil.which(command) is None:
            raise SystemExit(f"Required command is missing: {command}")

    selected = list(BASE_PACKAGES)
    for option, package in OPTIONAL_PACKAGES.items():
        if getattr(arguments, f"with_{option.replace('-', '_')}"):
            selected.append(package)

    arguments.destination.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="ergenos-eac-import-") as temporary_name:
        temporary = Path(temporary_name)
        database = temporary / "cachyos.db"
        signature = temporary / "cachyos.db.sig"
        download(f"{REPOSITORY}/cachyos.db", database)
        download(f"{REPOSITORY}/cachyos.db.sig", signature)

        gpg_home = temporary / "gnupg"
        gpg_home.mkdir(mode=0o700)
        run("gpg", "--batch", "--homedir", str(gpg_home), "--import", str(key),
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        verify_signature(gpg_home, signature, database)

        extracted = temporary / "database"
        extracted.mkdir()
        run("bsdtar", "-xf", str(database), "-C", str(extracted))
        records = {}
        for description in extracted.glob("*/desc"):
            fields = parse_description(description)
            records[fields["NAME"][0]] = fields

        missing = sorted(set(selected) - records.keys())
        if missing:
            raise SystemExit("Packages missing from signed CachyOS database: " + ", ".join(missing))

        kernel_version = records["linux-cachyos-eac"]["VERSION"][0]
        imported = []
        for name in selected:
            fields = records[name]
            filename = fields["FILENAME"][0]
            package = arguments.destination / filename
            cachyos_signature = arguments.destination / f"{filename}.cachyos.sig"
            download(f"{REPOSITORY}/{filename}", package)
            download(f"{REPOSITORY}/{filename}.sig", cachyos_signature)
            if sha256(package) != fields["SHA256SUM"][0]:
                raise SystemExit(f"SHA-256 mismatch: {filename}")
            verify_signature(gpg_home, cachyos_signature, package)

            if name.startswith("linux-cachyos-eac-") and name != "linux-cachyos-eac":
                dependency = f"linux-cachyos-eac={kernel_version}"
                if dependency not in fields.get("DEPENDS", []):
                    raise SystemExit(f"Kernel module version mismatch: {name}")

            imported.append({
                "name": name,
                "version": fields["VERSION"][0],
                "filename": filename,
                "size": package.stat().st_size,
                "sha256": fields["SHA256SUM"][0],
                "source": f"{REPOSITORY}/{filename}",
            })
            print(f"Verified {name} {fields['VERSION'][0]}")

        manifest = arguments.destination / "cachyos-eac-import.json"
        manifest.write_text(json.dumps({
            "schema_version": 1,
            "repository": REPOSITORY,
            "repository_signer": CACHYOS_FINGERPRINT,
            "packages": imported,
        }, indent=2) + "\n")
        print(f"Import manifest: {manifest}")
        print("The .cachyos.sig files prove origin. Create separate .sig files with the ErgenOS package key before repo-add.")


if __name__ == "__main__":
    main()
