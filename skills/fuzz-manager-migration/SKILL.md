---
name: fuzz-manager-migration
description: >-
  Use this skill to migrate an existing project onto fuzz-manager (the
  Fobos-NT fork of oss-fuzz): author its Dockerfile, build.sh, project.yaml,
  assets/ fuzz harnesses, seed corpus, and sydr-fuzz configs, and wire GitLab
  CI so build_fuzzers, check_build, run_fuzzer, and coverage all pass. Use it
  when the user asks to port, convert, or wrap a project for fuzz-manager, add
  a fuzz target or harness for it, or troubleshoot a fuzz-manager pipeline
  failure (target not found, seed corpus not picked up, sydr-fuzz config
  errors, engine selection). Covers JVM (Jazzer), C/C++, Python, Go, Rust, and
  JavaScript. Do not use it for general debugging (gdb, segfaults),
  benchmarking or load testing, standalone Docker/CI work, or fuzzing with
  other tools (raw libFuzzer/AFL++, upstream oss-fuzz) outside fuzz-manager.
---

# fuzz-manager migration

Wrap an existing project into the fuzz-manager contract, then verify the full
loop (build → run → coverage). The goal is not to rewrite the project but to
produce these artifacts and make them work end-to-end:

- `Dockerfile` — build environment + sources;
- `build.sh` — build and place fuzz targets into `$OUT`;
- `project.yaml` — language, sanitizers, engines;
- `assets/` — harnesses, proto, dictionaries, seed corpus, sydr configs;
- `.gitlab-ci.yml` — build / fuzz / coverage / triage.

## Quick decision table

| Language     | Base image                          | Harness entrypoint                    | Build helper / notes                |
| ------------ | ----------------------------------- | ------------------------------------- | ----------------------------------- |
| C / C++      | `base-builder`                      | `LLVMFuzzerTestOneInput`              | `$CXX $CXXFLAGS ... $LIB_FUZZING_ENGINE` |
| JVM          | `base-builder-jvm`                  | `fuzzerTestOneInput(...)` (Jazzer)    | javac + Jazzer wrapper script       |
| Python       | `base-builder-python`               | `TestOneInput` (Atheris)              | `compile_python_fuzzer`             |
| Go           | `base-builder-go`                   | native fuzz function                  | `compile_native_go_fuzzer`          |
| Rust         | `base-builder-rust`                 | `fuzz_target!` (cargo-fuzz)           | cargo build + copy binary           |
| JavaScript   | `base-builder-javascript`           | Jazzer.js `fuzz` export               | `compile_javascript_fuzzer`         |

See `references/languages/` for per-language details and harness templates.

## Workflow

1. **Recon.** Determine language, build system, runtime deps, existing fuzz
   targets/corpus, and the exact version/branch to pin. Do not delete old
   scripts until the replacement is proven.
2. **Write `project.yaml`.** `language`, `sanitizers`, `fuzzing_engines`,
   `main_repo`, `homepage`.
3. **Write `Dockerfile`.** Inherit the right `base-builder-<language>`, clone
   sources into `$SRC/<repo>`, install deps, `COPY build.sh` and `assets`.
4. **Write harnesses under `assets/<target>/`.** One directory per target;
   shared helpers go into `assets/common/`.
5. **Write `build.sh`.** Build the project and place executable targets into
   `$OUT`, plus optional `<target>.dict`, `<target>.options`,
   `<target>_seed_corpus.zip`, `<target>-sydr.toml`.
6. **Verify.** Run the commands in `references/commands.md` locally, then wire CI.

Read `references/examples.md` to see the canonical layouts from fuzz-manager's
own `test_projects/`.

## Project structure

```text
project/
├── Dockerfile
├── build.sh
├── project.yaml
├── assets/
│   ├── common/                  # shared harness helpers, if any
│   └── <target>/
│       ├── harness + proto
│       ├── <target>-sydr.toml
│       └── seed_corpus/
├── sources/<repo>/              # only for FM_MODE=dev
├── corpus/<target>/             # working corpus, usually git-ignored
└── .gitlab-ci.yml
```

## Contract details (see references)

- **`project.yaml` quirks** and engine selection → `references/gotchas.md`.
- **`build.sh` contract** and per-language build snippets →
  `references/languages/`.
- **Full command and flag reference** → `references/commands.md`.
- **sydr-fuzz config schema and CI paths** → `references/sydr.md`.
- **Failure → cause → fix table** → `references/gotchas.md`.
- **Validation helper** → run `scripts/validate_out.sh <OUT_DIR>`.

## Definition of done

The migration is complete when:

1. `Dockerfile` builds from scratch.
2. `build.sh` produces all targets in `$OUT`.
3. `project.yaml` is correct.
4. `assets/` is organized per target.
5. Seed corpus and sydr configs are picked up.
6. `build_fuzzers`, `check_build`, `run_fuzzer`, and `coverage` pass locally.
7. CI artifact paths match reality.
8. README documents build, run, coverage, and `FM_MODE=dev`.
9. No leftover artifacts or unused configs.
10. No `git commit`/`git push` without an explicit request.

## Reference index

- `references/commands.md` — commands, flags, environment variables.
- `references/sydr.md` — sydr-fuzz `[jazzer]`/`[libfuzzer]`/`[aflplusplus]`/`[cov]`.
- `references/gotchas.md` — subtle points and how to diagnose them.
- `references/examples.md` — fuzz-manager `test_projects` as references.
- `references/languages/{c-cpp,jvm,python,go,rust,javascript}.md` — per-language notes.
- `scripts/validate_out.sh` — deterministic `$OUT` layout check.
