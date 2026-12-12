# Changelog

## 0.2.0 — 2026-12-12

### Added

- Added project logos, application icons, and a security policy with a threat model.

### Changed

- Raised the build requirement to Zig 0.17.1. Use `zig build -Doptimize=safe` for an optimized build with runtime safety checks.
- Updated the AVR verification scripts and NES packaging to use Zig 0.17.1.

### Fixed

- Restored the SHA-256 verification fixture for the new AVR code generator.

## 0.1.0 — 2026-10-15

### Added

- Static translation of AVR8 machine code to NMOS 6502, 65C02, and 65816.
- Control-flow analysis, peephole optimization, and a verification harness.
