# Security Policy

## Supported versions

| Version | Supported |
|---------|-----------|
| 0.1.0 (current, `src/main.zig:34`, `build.zig.zon`) | Best effort — see threat model |
| Pre-release / unreleased | No |

Requires Zig >= 0.15.2 (`build.zig.zon: minimum_zig_version`). Build with
`zig build -Doptimize=ReleaseSafe` for runtime bounds checks.

## Reporting a vulnerability

No dedicated security contact is published for this project yet. To report a
vulnerability, open an issue in this repository describing the affected file,
input, and observed behavior. Do not attach credentials or data you do not own.

There is no documented timeline or release process for security fixes; a fix
is expected to land as a normal commit. Do not rely on unpublished handling
timelines.

## Security claims (verified against code, 2026-11-04)

- `avr2mos` is a local CLI translator with no network listener, no
  authentication, and no stored credentials. It processes untrusted AVR
  ELF/binary files and writes 6502 binaries to caller-chosen paths.
- See `docs/THREAT_MODEL.md` for the full model, known gaps (ELF section
  bounds validation, input size limits, output-path handling), and mitigations
  in place. Known gaps are documented there, not hidden here.
- The translator is not a sandbox or a security boundary: translated output
  runs with full authority on the target 6502 hardware.
