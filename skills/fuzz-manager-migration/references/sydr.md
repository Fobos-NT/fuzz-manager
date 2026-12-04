# sydr-fuzz configuration

Config file name: `$OUT/<target>-sydr.toml`.

## Layout and variables

```toml
out = "$FUZZER_OUT"
exit-on-time = 7200
```

- `out = "$FUZZER_OUT"` — fuzz-manager substitutes the real output dir.
- `exit-on-time` — optional: stop after N seconds without coverage growth.
- Use `$CORPUS_DIR` (input corpus) and `-jobs=$WORKERS_NUM` in `args`.
- Keep `cmin = false`: fuzz-manager runs `sydr-fuzz cmin` itself and controls
  it via `--no_cmin`. Do not double-minimize.

## `[jazzer]` (JVM)

```toml
[jazzer]
path = "/out/libfuzzer_address_build/jazzer/bin/jazzer"
agent_path = "/out/libfuzzer_address_build/jazzer/bin/jazzer_standalone.jar"
args = "--cp=/out/libfuzzer_address_build/app-fuzz.jar:... $CORPUS_DIR"
target_class = "fuzz.MyFuzzer"
cmin = false
jacocolib = "/out/libfuzzer_address_build/jacoco/lib"
jacoco_args = "excludes=com.code_intelligence.jazzer.*\\:com.sun.tools.attach.VirtualMachine"

[cov]
source = "src/main/java:/out/libfuzzer_address_build/src"
```

- `path` — Jazzer launcher binary.
- `agent_path` — **required**. sydr-fuzz defaults to
  `/usr/local/lib/jazzer_standalone_deploy.jar`, which does not exist in
  `base-runner`; always set it explicitly.
- `args` — Jazzer + libFuzzer args; put `--cp=`, `--instrumentation_includes=`,
  `-jobs=`, `-max_len=`, and the input corpus `$CORPUS_DIR` here.
- `target_class` — class with `fuzzerTestOneInput`.
- `jacocolib` — directory with JaCoCo jars (`jacocoagent.jar`, `jacococli.jar`).

## `[libfuzzer]`

```toml
[libfuzzer]
path = "/out/libfuzzer_address_build/<target>"
args = "-dict=/out/libfuzzer_address_build/<target>.dict -jobs=$WORKERS_NUM $CORPUS_DIR"
cmin = false
```

## `[aflplusplus]`

```toml
[aflplusplus]
path = "/afl"
args = "-t 5000 -i $CORPUS_DIR"
target = "/out/afl_address_build/<target> @@"
jobs = 6
cmin = false
```

## `[cov]`

- C/C++/Rust/Go: `target = "/out/<target> @@"`, optional `source`.
- JVM: `source` is a colon-separated list of Java source roots.

## Paths and CI

CI extracts the build artifact into `/out/<engine>_<sanitizer>_build`, for
example `/out/libfuzzer_address_build`. Write absolute paths that match that
directory. Local sydr-fuzz runs must therefore use `--use_separate_dir` so the
same layout exists:

```bash
fuzz-manager build_fuzzers --sanitizer=address --use_separate_dir .
SYDR_PATH=/path/to/sydr-fuzz \
fuzz-manager run_fuzzer --engine=sydr-fuzz --timeout=10 . <target>
```

sydr-fuzz validates the paths in the config; relative paths are resolved
against the process working directory and are a common source of errors. Prefer
explicit absolute paths under the build directory.

For JVM, `compile` rejects `--engine=sydr-fuzz`; build with libfuzzer and run
with sydr-fuzz instead.
