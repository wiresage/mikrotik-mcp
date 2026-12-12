# Local RouterOS 7.25.3 integration image

This image follows the QEMU/CHR layout of [`EvilFreelancer/docker-routeros`](https://github.com/EvilFreelancer/docker-routeros/blob/master/Dockerfile), pinned to upstream script commit `d4208102de147be3c7f5b3a4529ab24d34f04c5a` and RouterOS 7.25.3. MikroTik's `install-image-7.25.3.zip` is x86 installer media, not a bootable CHR runtime disk; the Dockerfile checks that its bundled `14.npk` is byte-identical to the separately downloaded official `container-7.25.3.npk`, then boots the matching CHR disk as the upstream test harness expects.

Build the image and stage package installation with RouterOS' `.auto.npk` mechanism:

```bash
docker build -f tests/integration/routeros-image/Dockerfile \
  -t mikrotik-mcp/routeros:7.25.3-container-bootstrap \
  tests/integration/routeros-image
uv run python tests/integration/routeros-image/prepare_image.py
```

The preparation script uploads the official package as `container-7.25.3.auto.npk`, waits for RouterOS to install it and reboot, enables container device-mode, power-cycles the CHR VM, verifies both prerequisites, then commits the prepared disk as `mikrotik-mcp/routeros:7.25.3-container`. It requires Docker Desktop, network access and the repository's Python dependencies. The package and RouterOS disk are build artifacts and are not committed.

Run the integration suite with the prepared image:

```bash
MIKROTIK_TEST_ROUTEROS_IMAGE=mikrotik-mcp/routeros:7.25.3-container \
  uv run pytest -m integration -q
```

The guest is x86 CHR under QEMU; it validates RouterOS 7.25.3 CLI behavior but does not replace testing on physical RouterBOARD hardware or other CPU architectures.
