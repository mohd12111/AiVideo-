# Universal Industry Presets & LUTs

Presets live in `presets/` and are 100% product-agnostic:

| Preset ID | Default LUT | Best For |
| --- | --- | --- |
| `general_clean` | `assets/luts/neutral_film_balance.cube` | Talking head, explainers, interviews |
| `industrial_mechanical` | `assets/luts/cool_industrial.cube` | Bearings, motors, CNC, automotive, tools |
| `ecommerce_product` | `assets/luts/golden_product.cube` | Hero product reels, packaging, unboxings |
| `food_beverage` | `assets/luts/warm_commercial.cube` | Cafes, restaurants, packaged foods |
| `real_estate_local` | `assets/luts/warm_commercial.cube` | Interiors, walk-throughs, local services |
| `software_saas` | `assets/luts/high_contrast_doc.cube` | Demos, tutorials, founders, walkthroughs |

## Creating a Custom Preset
Copy any file in `presets/`, update `id`, `name`, `color_tokens`, `audio_design`, and `look_and_motion.lut_file`, then validate with:
```bash
python tests/smoke_test.py
```
