# Rust

## Base image

`ghcr.io/fobos-nt/fuzz-manager/base-builder-rust`

## Harness (cargo-fuzz)

```rust
fuzz_target!(|data: &[u8]| {
    let _ = mylib::parse(data);
});
```

## build.sh

Build with cargo-fuzz and copy the binary into `$OUT`:

```bash
cd "$SRC/<project>/fuzz"
cargo fuzz build <target> --release
cp "target/release/<target>" "$OUT/<target>"
```

## Notes

- The binary must be self-contained: either statically linked or its shared
  libraries must be present in a custom run image.
- Watch for `libfuzzer-sys` version compatibility with the base image's clang.
