# Gotchas and how to diagnose them

Use this as a "symptom → cause → fix" reference.

| Symptom | Cause | Fix |
| --- | --- | --- |
| `--engine=sydr-fuzz` is ignored | `project.yaml` has the **singular** key `fuzzing_engine`; helper.py reads it and overrides the CLI flag | Use only the plural `fuzzing_engines`, or remove the singular key |
| `fuzzing_engine not specified` warning | Helper only parses the singular key, plural is not recognized | Expected; harmless. It means the CLI/CI `--engine` is honored |
| Fuzz target not found | `run_fuzzer`/`check_build` only see executable files in the `$OUT` root | Put targets at `$OUT/<target>`; keep helper jars/bins in subdirectories |
| Script target rejected | Script wrappers must contain the literal `LLVMFuzzerTestOneInput` marker | Add the marker (comment or string) to JVM/Python/JS wrappers |
| `$OUT` empty inside the target | `run_fuzzer` runs `unset OUT` before invoking the target | Use `this_dir=$(dirname "$0")`, never `$OUT` in the wrapper |
| Seed corpus not used | `run_fuzzer` extracts `$OUT/<target>_seed_corpus.zip`; coverage does not | Provide the zip for fuzzing and `corpus/<target>/` for coverage |
| `assets/corpus` disappears from git | `.gitignore` pattern `corpus/` matches any directory named corpus | Anchor the rule: `/corpus/` |
| `check_build` fails with `CLEAN: unbound variable` | base runner uses `set -u` and `check_build` does not pass `CLEAN` | Locally pass `-e CLEAN=False -e WORKERS_NUM=1 -e CMIN=False` |
| `--pull_build` looks for `sydr-fuzz_<san>_build` | Artifact name derives from the **run** engine, not the build engine | Download the `libfuzzer_<san>_build` artifact manually or adjust CI |
| sydr config: `agent_path ... does not exist` | sydr-fuzz defaults `agent_path` to a path absent in `base-runner` | Set `agent_path` explicitly to the real `jazzer_standalone.jar` |
| sydr config: `path ... doesn't exist` | Build sits in `/out/<engine>_<sanitizer>_build`, not `/out` | Point paths at `/out/libfuzzer_address_build/...` and build with `--use_separate_dir` |
| JVM coverage report empty/missing sources | Coverage looks for `*.class` under `$OUT/$SRC` and `java` dirs for sources | Compile classes and keep sources inside `$SRC/...` so `compile` copies them to `$OUT/src` |
| `@ValuePool`/`@NotNull` not compiling | Base image ships an older Jazzer without the annotations | Vendor a newer Jazzer into `$OUT/jazzer/` and reference it explicitly |
| Behavior differs from a JDK-11 build | Runtime is `base-runner` with JDK 17, even if the build used JDK 11 | Bundle a JDK in `$OUT` or use a custom `--run-img` if JDK 11 matters |
| Coverage of local corpus fails to download | `coverage` downloads corpus from Nexus by default | Pass `--no-corpus-download` and keep `corpus/<target>/` populated |

## Engine and sanitizer constraints for JVM

`compile` hard-errors unless:

- engine is `libfuzzer` or `wycheproof`;
- sanitizer is one of `address`, `undefined`, `coverage`, `none`, `introspector`;
- architecture is `x86_64`.

## Artifact naming conventions

- Build artifact: `<engine>_<sanitizer>_build` (e.g. `libfuzzer_address_build`).
- Fuzzing output: `out/<target>_out/` (not `out/<target>/fuzz_out/`).
- Seed corpus: `<target>_seed_corpus.zip`.
- Dictionary/options: `<target>.dict`, `<target>.options`.
- sydr config: `<target>-sydr.toml`.
