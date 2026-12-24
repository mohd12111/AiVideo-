# Contributing to Open Video Studio

Thank you for helping make local, zero-token video editing accessible for every product and business!

## What We Love
- New **universal industry presets** in `presets/` (keep them product-agnostic — no private brands).
- Original math-generated `.cube` LUTs in `assets/luts/`.
- Cleaner HyperFrames templates in `assets/templates/`.
- Installer fixes for Windows, macOS, and Linux distributions.

## Before Opening a PR
1. Run `python tests/check_repo_hygiene.py` — must report **0 leaks** (no videos, audio, HDRIs, ONNX models, client logos, or hardcoded local paths).
2. Run `python tests/smoke_test.py` — must pass **100%**.
3. Compile all Python scripts: `python -m compileall -q scripts studio tests`.
4. Keep changes modular, portable (`Path(__file__).resolve()`), and free of paid API requirements.
