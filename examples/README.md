# Examples

- `sample-shop/`: a small **synthetic** web shop, used by the demonstration and the benchmarks.
- `srcfold.toml`: every configuration option, with its default or a typical value.
- `output/`: real exports of the sample shop.

Regenerate the exports from the root of this repository with:

```console
srcfold examples/sample-shop --task "Fix authentication token expiration" --budget 3000 --output examples/output/context.md
srcfold examples/sample-shop --task "Fix authentication token expiration" --budget 3000 --output examples/output/context.json
```
