# GEO-INFER worked examples

Each folder documents one runnable example in short, numbered pages: the
scenario, the model, how active inference is used, how to run it, what it writes,
how it is verified and how to extend it. The pages summarize and link the
module reference instead of repeating it.

- Homeward: an adult salmon infers its position and homes up the lower Smith
  River from noisy habitat and odor cues. [Homeward](homeward/README.md)

To add an example, follow
[Extending Homeward and writing your own example](homeward/11-extending-and-experiments.md).

## Verify documentation changes

From the repository root, run the canonical documentation gate.

```bash
uv run --frozen python scripts/gate.py docs
```
