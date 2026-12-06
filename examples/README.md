# Examples

- `scene.usda` + `base.usda`: the original submitted example. Ball is red, radius remains 1.0, Ghost is removed.
- `composition/scene.usda`: a larger demo of references, internal relationship remapping, sublayer precedence, multiple selected variant sets, and local overrides. The flattened output has two separated spheres with standard `primvars:displayColor` arrays and transform attributes.

```bash
./run.sh --phase ir examples/composition/scene.usda
./run.sh --phase codegen examples/composition/scene.usda > flattened.usda
```

If OpenUSD tools are installed separately, open `flattened.usda` with `usdview flattened.usda`. No viewer or OpenUSD library is needed by PrismUSD itself.
