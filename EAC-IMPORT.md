# Importing EAC packages

ErgenOS uses the official CachyOS EAC kernel and boot manager until Epic trusts
an ErgenOS signing key. These binaries must not be rebuilt or modified because
their Secure Boot signatures are part of the EAC trust chain.

The importer downloads only the named EAC packages. It verifies the signed
CachyOS repository database, the SHA-256 recorded in that database and the
detached CachyOS signature of every package. It does not enable a CachyOS
repository on an ErgenOS installation.

Example for Intel or AMD graphics:

```bash
python3 tools/import-cachyos-eac.py /tmp/ergenos-eac-packages
```

Example for Turing or newer NVIDIA graphics:

```bash
python3 tools/import-cachyos-eac.py \
  --with-nvidia-open \
  /tmp/ergenos-eac-packages
```

The imported package archives remain byte-for-byte identical to CachyOS. The
`.cachyos.sig` files are retained as source proof. Before adding the packages to
the ErgenOS repository, create separate `.sig` files with the ErgenOS package
signing key and follow `RELEASING.md`.

`systemd-boot-cachyos-signed` depends on an exact systemd version. Import a new
matching build whenever Arch updates systemd. Kernel-specific NVIDIA, ZFS and
r8125 packages must always match the imported EAC kernel version.
