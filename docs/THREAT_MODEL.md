# Threat Model — avr2mos

Last reviewed: 2026-11-04. Scope: repository code at `0.1.0` (`src/main.zig:34`).
Owner / review cadence: not recorded in-repo — assign before relying on this model.

## Risk-ranked summary

| # | Threat | Risk | Location |
|---|--------|------|----------|
| T1 | Malformed ELF section headers cause out-of-bounds slice / OOM in translator | High | `src/reader.zig:39-97` |
| T2 | Unbounded input file read (whole file into memory, no size cap) — DoS / OOM | High | `src/reader.zig:22-23` |
| T3 | Arbitrary file overwrite via `--output` / `--report` / `.map` (no sandbox, truncates on create) | Medium | `src/main.zig:355-388` |
| T4 | Command injection in Python verification harnesses (`shell=True` with interpolated paths) | Medium | `scripts/verify*.py`, `scripts/verify*.py` family |
| T5 | Malformed ELF string-table / name slicing panics, crashes translator on untrusted file | Medium | `src/reader.zig:66-80` |
| T6 | Untrusted AVR binary translated to 6502 binary that runs on target hardware without integrity/authenticity check | Medium | `src/main.zig:320-358`, `src/emitter.zig` |
| T7 | Path traversal via CLI-supplied paths (no canonicalization, relative to cwd) | Low | `src/main.zig:187-388`, `src/reader.zig:19` |
| T8 | Information disclosure via debug prints / reports (file names, sizes, VMAs) | Low | `src/main.zig:308-377` |

## 1. Attack surface inventory

**Entry points (all local CLI, no network):**
- CLI args parsed manually in `src/main.zig:187-250`: `--input`, `--output`, `--report`, `--cpu`, `--mode`, `--format`, `-O*`, `--no-runtime-helpers`, `--emit-symbol-map`, `schema`, `version`, `translate`, `-h/--help`. Unknown args exit 2 (`src/main.zig:248`).
- Input file: `src/reader.zig:18-37` — any file path given via `--input`. ELF (magic `\x7fELF`) parsed as Elf32 in `src/reader.zig:39-97`; otherwise treated as raw AVR binary.
- Output files written unconditionally (truncate/create): `--output` (`src/main.zig:355`), `--report` (`src/main.zig:374`), `<output>.map` when `--emit-symbol-map` (`src/main.zig:385`).
- Stdout: schema JSON (`src/main.zig:139-159`), version, help, JSON result (`src/main.zig:359-367`), progress on stderr.
- No environment variables read, no network listeners, no IPC, no scheduled jobs, no admin/debug HTTP ports. Stdlib only; no third-party dependencies in `build.zig.zon` (`.dependencies = .{}`).

**Python harnesses (scripts/, not shipped in binary):**
- `scripts/verify.py`, `verify_std.py`, `verify_std2.py`, `verify_sha256.py`, `verify_chip8.py`: `subprocess.Popen(..., shell=True)` with string-interpolated commands (`scripts/verify.py:6-10`). `scripts/build_nes.py` uses list-form `subprocess.run` (safer).
- `scripts/check_targets.py`: `subprocess.check_output(['zig','targets'])` — list form, no shell.

**Surface added by build:** `build.zig:3-127` — standard Zig build; no network fetch (no deps). Pinned Zig >=0.15.2 (`build.zig.zon:minimum_zig_version`).

**Drift:** model created 2026-11-04; no prior model existed. No stale entries.

## 2. Trust boundaries and data flow

```
untrusted AVR ELF/binary ──► avr2mos CLI ──► 6502 binary (+ report/map) ──► 6502 target hardware
        ▲                         │                    │
        │                         ▼                    ▼
        │                local filesystem      runs with full authority
        │                (cwd-relative paths)  of target MCU (no sandbox)
```

- **User → app:** CLI args + input file are fully untrusted. No authn/authz (single-user local tool).
- **App → filesystem:** paths from CLI used directly with `std.fs.cwd()` (`src/main.zig:163,355,374,385`; `src/reader.zig:19`). No allowlist, no `../` rejection, no symlink check.
- **App → output binary:** translated 6502 code runs on bare-metal target with no runtime isolation (`README.md: Memory Model`, `src/translator.zig`, `src/emitter.zig`). Translator is not a sandbox.
- **Build → runtime:** `zig build` produces `zig-out/bin/avr2mos`; build scripts fetch nothing. Reproducibility/signing not addressed.
- **Secrets:** none held, none read. No credentials in code (`rg` for env/credentials: none in `src/`; `.env` gitignored, not read). No rotation applicable.

**Privilege transitions:** none in-process. The only escalation is *by design*: untrusted AVR code becomes executable 6502 code for target hardware. Any AVR program's I/O (`in`/`out`/`sbi`/`cbi`) maps to 6502 zero-page $20–$5F (documented in README) — a hostile input binary can drive target hardware.

**Validation/authentication points:**
- ELF magic check only (`src/reader.zig:26`). No ELF header field validation beyond `e_shstrndx` bounds (`src/reader.zig:64`).
- CPU/mode/format enums validated (`src/main.zig:195-230`); other args are free-form paths.
- No input size limit, no section offset/size bounds check, no string-table bounds check (see T1/T5).

## 3. Assets and impact

| Asset | Where | Impact if compromised |
|-------|-------|------------------------|
| Host filesystem (files writable by invoking user) | `--output`/`--report`/`.map` truncate-create `src/main.zig:355,374,385` | Arbitrary overwrite of user-writable files; data loss |
| Host memory / availability | Whole-file alloc `src/reader.zig:23`, section allocs `:82,87,92`, CFG/emitter growth | OOM crash, hang — DoS of translation |
| Target 6502 hardware / firmware integrity | Emitted binary `src/emitter.zig`, `src/translator.zig` | Hostile/malformed translation runs on MCU; bricked or unsafe device behavior; no signing |
| User's AVR source / build artifacts | Input file read whole, sections copied | Disclosure only via local FS; low |
| CI runner (if scripts run there) | `scripts/verify*.py` shell=True | Command injection → runner compromise |

No credentials, signing keys, PII, or network data held.

## 4. Threats per boundary (STRIDE, tied to entry points)

**User → app / ELF parser (`src/reader.zig:39-97`, `src/main.zig:187-250`):**
- *Tampering:* crafted ELF section headers (`e_shoff`, `e_shentsize`, `sh_offset`, `sh_size`, `sh_name`) flow unchecked into slice expressions `contents[shoff + i*e_shentsize..]`, `contents[sh_offset..sh_offset+sh_size]`, `shstrtab[shdr.sh_name..]` — out-of-bounds panic in ReleaseSafe / memory-unsafe behavior. No check that `sh_offset+sh_size <= contents.len` (T1, T5).
- *Denial of service:* `getEndPos()` then `readToEndAlloc(file_size)` with no cap (T2); giant `sh_size` triggers huge `allocator.alloc` (T1). One malformed/large file kills process.
- *Spoofing:* non-ELF file silently treated as raw binary (`src/reader.zig:29-36`) — mislabeled input translated without warning.
- *Repudiation:* no logging/audit trail; only stderr progress (`src/main.zig:308-316`). No record of who translated what.
- *Information disclosure:* error values printed (`src/main.zig:318-337`); low sensitivity.
- *Elevation of privilege:* none within process.

**App → filesystem (`src/main.zig:355-388`):**
- *Tampering:* `--output`/`--report` paths truncate existing files; `--emit-symbol-map` derives `<output>.map` (`src/main.zig:380-385`). Caller (or a wrapper script / CI job passing attacker-influenced paths) can overwrite arbitrary user-writable files (T3). No confirmation, no directory check.
- *Information disclosure:* reports and symbol maps written to caller-chosen paths contain VMAs/sizes (`src/emitter.zig: generateReport/generateSymbolMap`).

**App → translated binary → target (`src/translator.zig`, `src/emitter.zig`, `src/cfg.zig`):**
- *Tampering / EoP:* translator emits code for every AVR opcode in input; I/O instructions map to target hardware registers. A malicious AVR binary becomes equally malicious 6502 code — expected function, documented as named gap (T6). No code signing, no allowlist of opcodes.
- *DoS:* pathological CFG/optimizer loops on crafted input — `src/cfg.zig:22`, `src/optimizer.zig` iterate until convergence; no fuel/iteration cap found. Unbounded output size possible.
- *Information disclosure:* `.data`/`.rodata` copied verbatim into output (`src/main.zig:339-348`); embedded secrets in input propagate to binary.

**Python harnesses (`scripts/verify*.py`):**
- *Tampering / EoP:* `shell=True` + f-string command construction — a filename/path containing shell metacharacters (`;`, `&&`, `$()`, spaces) executes arbitrary commands if the script is pointed at attacker-named files (T4). Hand off to sec-review; not fixed here.

## 5. Mitigations mapping

| Control | Covers | File |
|---------|--------|------|
| Toolchain safety (Zig ReleaseSafe bounds checks) | Panic instead of silent memory corruption on OOB slices | build (`-Doptimize=ReleaseSafe` in README); Zig runtime |
| ELF string-table index check | One OOB case: `shstrndx >= e_shnum` | `src/reader.zig:64` |
| Enum validation for `--cpu/--mode/--format`, unknown-arg exit 2 | Argument spoofing / confusion | `src/main.zig:195-250` |
| JSON escaping of paths in JSON output (`jsonEscape`) | Log/output injection in JSON mode | `src/main.zig:122-138,361-367` |
| `sameBytes` idempotency check before reporting `changed` | Avoids misleading change reporting | `src/main.zig:162-170` |
| `build_nes.py`, `check_targets.py` list-form subprocess | No shell injection in those scripts | `scripts/build_nes.py:9`, `scripts/check_targets.py:2` |

**No mitigation (named gaps, ranked):**
1. No ELF section offset/size bounds validation — `src/reader.zig:56-97` (T1/T5). High exploitability (any untrusted ELF), impact crash/DoS.
2. No input size cap — `src/reader.zig:22-23` (T2). Trivially triggered.
3. No output-path containment — `src/main.zig:355-388` (T3). Exploitable via CLI/CI wrapper.
4. `shell=True` in 5 verify scripts (T4).
5. No output signing / opcode policy for target (T6) — accepted risk for a translator? Must be explicit decision, not silent.
6. No audit log (T8 adjacent, §8).

**Single points of failure:** `reader.readInput` is the sole validation point for untrusted binary data — its gaps expose every downstream stage (CFG, translator, emitter, optimizer) to malformed slices/sizes.

## 6. Abuse cases

- **Hostile authenticated user:** N/A — no auth, single-user local CLI. Abuse is by whoever controls args/input file (local user, CI job, or a service wrapping the CLI).
- **Wrapper/CI abuse:** a build service that forwards user-supplied file names to `--output` or to `scripts/verify.py` (shell=True) allows path overwrite (T3) and command injection (T4). Enabling paths: `src/main.zig:355` `createFile(output_path)`, `scripts/verify.py:6-10` `Popen(cmd, shell=True)`.
- **Resource exhaustion:** submit a multi-GB file as `--input`; `readToEndAlloc` attempts full allocation (T2). Or craft ELF with large `sh_size` (T1).
- **Downstream firmware abuse:** translate a hostile AVR binary and flash the result — output has full target-hardware authority (T6). Documented, not demonstrated.
- **Client-side enforcement:** none — all enforcement is local; no server to trust.

## 7. Document quality

- This file: starter model (risk-ranked summary + internet-facing/auth boundaries first — N/A here: no network, no auth; local CLI + ELF parser + output binary are the critical boundaries). Sections 1–6 included in compact form; expand per-boundary STRIDE only when sec-review needs it.
- `SECURITY.md`: did not exist; created alongside this file with accurate claims only (no disclosure contact invented, no supported-version promise beyond `0.1.0` / Zig >=0.15.2 as declared in `build.zig.zon`).
- README claims checked: "full translation", "100+ instructions", ELF section support — consistent with `src/reader.zig` (`.text/.data/.rodata`), `src/translator.zig`, `src/decoder.zig`. No mitigation claims found in README/docs that code contradicts.
- Drift check method: every entry point/boundary/mitigation above carries a file reference; re-verify with `rg` against `src/main.zig`, `src/reader.zig`, `scripts/`.

## 8. Response readiness (note only)

- No audit trail: failures print to stderr only (`src/main.zig:308-337`); no structured log of inputs/outputs/hash. Investigating a bad translation relies on keeping the input file + `--report`.
- No documented vulnerability-reporting path: `SECURITY.md` (new) states the gap plainly — no contact invented.
- Threat-model owner and review cadence: not recorded. Note only, per instructions.
