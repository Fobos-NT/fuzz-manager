#!/usr/bin/env bash
# Validate a fuzz-manager $OUT directory.
#
# Usage:
#   validate_out.sh [OUT_DIR]
#
# Checks:
#   - at least one executable fuzz target at the top level
#   - script targets contain the LLVMFuzzerTestOneInput marker
#   - optional per-target artifacts (.dict, .options, _seed_corpus.zip, -sydr.toml)
#
# Exit code 0 means the layout looks valid; 1 means it does not.

set -u

OUT_DIR="${1:-${OUT:-./out}}"

if [[ ! -d "$OUT_DIR" ]]; then
    echo "ERROR: output directory not found: $OUT_DIR" >&2
    exit 1
fi

status=0

# Ignore known helper files that live at the $OUT root.
find "$OUT_DIR" -maxdepth 1 -type f -executable \
    ! -name 'llvm-symbolizer' \
    ! -name 'jazzer_driver' \
    ! -name 'jazzer_driver_with_sanitizer' \
    ! -name 'jazzer_agent_deploy.jar' \
    ! -name 'jazzer_junit.jar' \
    -print0 | sort -z | while IFS= read -r -d '' target; do
    name=$(basename "$target")
    echo "target: $name"

    if file "$target" | grep -qiE 'script|text'; then
        if ! grep -q 'LLVMFuzzerTestOneInput' "$target"; then
            echo "  WARN: script target lacks 'LLVMFuzzerTestOneInput' marker" >&2
        fi
    fi

    [[ -f "$OUT_DIR/$name.dict" ]] && echo "  .dict"
    [[ -f "$OUT_DIR/$name.options" ]] && echo "  .options"
    [[ -f "$OUT_DIR/${name}_seed_corpus.zip" ]] && echo "  _seed_corpus.zip"
    [[ -f "$OUT_DIR/${name}-sydr.toml" ]] && echo "  -sydr.toml"
done

# Count targets separately (the pipeline above runs in a subshell).
target_count=$(find "$OUT_DIR" -maxdepth 1 -type f -executable \
    ! -name 'llvm-symbolizer' \
    ! -name 'jazzer_driver' \
    ! -name 'jazzer_driver_with_sanitizer' \
    ! -name 'jazzer_agent_deploy.jar' \
    ! -name 'jazzer_junit.jar' | wc -l)

if (( target_count == 0 )); then
    echo "ERROR: no executable fuzz targets found in $OUT_DIR" >&2
    status=1
fi

exit "$status"
