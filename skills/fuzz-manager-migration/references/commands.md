# Commands and environment

## Install the CLI

```bash
git clone https://github.com/Fobos-NT/fuzz-manager
ln -s "$(pwd)/fuzz-manager/infra/helper.py" /usr/local/bin/fuzz-manager
```

All commands take a project path as an argument (`.` for the current directory).

## Build

```bash
fuzz-manager build_fuzzers .
fuzz-manager build_fuzzers --sanitizer=address .
fuzz-manager build_fuzzers --sanitizer=coverage .
fuzz-manager build_fuzzers --sanitizer=address --use_separate_dir .
```

Useful flags:

- `--sanitizer` — `address`, `coverage`, `undefined`, `none`, `memory`, `thread`, `introspector`, `hwaddress`.
- `--engine` — `libfuzzer`, `afl`, `sydr-fuzz`, `honggfuzz`, `centipede`, `none`, `wycheproof`.
- `--use_separate_dir` — place output in `out/<engine>_<sanitizer>_build/`.
- `--clean` / `--no-clean`.
- `--push` — upload build artifact to Nexus.
- `--artifacts_tag` — tag the artifact archive.
- `--build_image_name` — override the image tag.
- `--no_build_project_image` — reuse an already-built/pulled image.
- `-e VAR=value` — extra environment for the build container.
- `source_path` / `--mount_path` — dev-mode source mounts.

## Check

```bash
fuzz-manager check_build . <target>            # one target
fuzz-manager check_build .                      # all targets
```

In some fuzz-manager versions `check_build` trips over an unset `CLEAN`
variable (the base runner uses `set -u`). Work around it locally with:

```bash
fuzz-manager check_build -e CLEAN=False -e WORKERS_NUM=1 -e CMIN=False .
```

## Run

```bash
fuzz-manager run_fuzzer --timeout=60 --workers=4 . <target>
```

Useful flags:

- `--engine` — fuzzing engine (run-time choice).
- `--sanitizer` — sanitizer of the build to run.
- `--timeout` — seconds.
- `--workers` — number of jobs.
- `--push_artifacts` / `--pull_artifacts` — Nexus round-trip of fuzzing output.
- `--pull_build` — download the build artifact (name derives from the **run** engine).
- `--artifacts_tag` — tag.
- `--no_cmin` — skip `sydr-fuzz cmin`.
- `--clean` — clean output dir.
- `--corpus-dir` — override corpus dir.
- `--run-img` — custom runtime image (must inherit `base-runner`).

### sydr-fuzz

```bash
SYDR_PATH=/path/to/sydr-fuzz \
fuzz-manager run_fuzzer --engine=sydr-fuzz --workers=4 . <target>
```

Build the artifact first with `--use_separate_dir` so it lands in
`out/<engine>_<sanitizer>_build/`, which the sydr config references.

## Coverage

```bash
fuzz-manager build_fuzzers --sanitizer=coverage .
fuzz-manager coverage --no-corpus-download --fuzz-target=<target> .
```

Useful flags:

- `--no-corpus-download` — use the local `corpus/<target>/` instead of Nexus.
- `--fuzz-target` — a single target.
- `--corpus-dir` — explicit corpus dir (requires `--fuzz-target`).
- `--pull_build` — download the coverage build artifact.
- `--push_artifacts` — merge and upload the report.
- `--engine` — engine (default libfuzzer).

Output: `out/report/` and `out/report_target/<target>/`.

## Triage (casr)

```bash
fuzz-manager casr --engine=libfuzzer --sanitizer=address --fuzz-target=<target> .
```

Useful flags:

- `--crash_dir` — explicit crashes dir.
- `--no-crashes-download` — use local `crashes/<target>/`.
- `--pull_build` — download build artifact.
- `--push_artifacts`, `--artifacts_tag`.
- `--dojo-url` / `--dojo-product` — upload to DefectDojo.

## Introspector

```bash
fuzz-manager introspector --public-corpora --push_artifacts .
```

## Environment variables

- `FM_MODE=work|dev` — `dev` mounts `sources/<repo>` into `/src/<repo>`.
- `SRC`, `OUT`, `WORK` — builder container paths (`/src`, `/out`, `/work`).
- `SYDR_PATH` — path to `sydr-fuzz` (mounted at `/sydr`).
- `NEXUS_USER`, `NEXUS_TOKEN`, `REPOSITORY_BASE_URL` — artifact storage.
- `DD_TOKEN`, `DOJO_URL` — DefectDojo.
