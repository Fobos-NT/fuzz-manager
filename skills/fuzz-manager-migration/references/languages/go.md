# Go

## Base image

`ghcr.io/fobos-nt/fuzz-manager/base-builder-go`

## Harness

A native Go fuzz function in the module:

```go
func FuzzParse(f *testing.F) {
    f.Add([]byte("seed"))
    f.Fuzz(func(t *testing.T, data []byte) {
        Parse(data)
    })
}
```

## build.sh

Use the provided helper to wrap the native fuzzer with libFuzzer:

```bash
compile_native_go_fuzzer "$SRC/<module>/<package>" <target>
```

or, for go-fuzz style, `compile_go_fuzzer`.

## Notes

- The module must be fully vendored or reachable; Go builds may need network
  access at build time.
- Make sure `go.mod`/`go.sum` are pinned so the build is reproducible.
