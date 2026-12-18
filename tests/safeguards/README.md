# Step 04A · Scene safeguards and automated checks

Use [check_suite.py](../../check_suite.py) to require a particular backend. A missing library can otherwise let native tests skip while the rest of the suite passes. The runner rejects unexpected skips, missing native code, a worker-limit mismatch, empty discovery and test failures. The NumPy job also rejects a leftover native binary.

**Current matrix.** The [defaults checks](../../test_defaults.py) add 14 tests to [Step 06](../motion/results/suite.json). [Step 06A](../../test_profile.py) adds ten more. [Step 06B](../../test_playback.py) adds 14. [Step 07A](../../test_station.py) adds 14. [Step 07B](../../test_city.py) adds 19. [Step 07C](../../test_phone.py) adds 18. [Step 07C.1](../gallery/README.md) adds 18, including the offline gallery replay. [Step 07D](../desk/README.md) adds 19 Desk tests. [Step 07E](../camera/README.md) adds 18 camera tests. [Step 07F](../fair/README.md) adds 21 tests. [Step 07G](../profiles/README.md) adds 20. [Step 07H](../noise/README.md) adds 14 surface and playback tests plus two gallery checks. [Step 07I](../seagrass/README.md) adds 18. [Step 07J](../atmosphere/README.md) adds 19. [Step 08A](../framing/README.md) adds 19. [Step 08A.1](../stability/README.md) adds 27. [Step 08B](../kit/README.md) adds 17. [Step 08B.1](../install/README.md) adds ten. [Step 08C](../textures/README.md) adds 16. [Step 08D](../dataset/README.md) adds 16. [Step 08E](../ortho/README.md) adds 16. [Step 08F](../holdout/README.md) adds six. [Step 08G](../carving/README.md) adds five. [Step 09](../speed/README.md) adds 14. [Native jobs](../speed/results/suite.json) pass 535 tests. NumPy passes 420 and skips 115 named tests.

## Local results after 04B

| Build | Discovered | Passed | Skipped |
|---|---:|---:|---:|
| NumPy only | 78 | 69 | 9 |
| Serial C | 78 | 78 | 0 |
| OpenMP, limit 1 | 78 | 78 | 0 |
| OpenMP, limit 8 | 78 | 78 | 0 |

The [historical 04B matrix](results.json) includes every skipped test name. Step 04A added 14 tests to the previous 59. Step 04B added five more, including one native-only check. The negative control requesting one worker with no library present failed as intended. [Renderer checks](../../.github/workflows/tests.yml) runs the four builds on GitHub.

Run from a fresh checkout before building C. Each check starts a separate process. The commands use Linux x86-64 and GCC.

```sh
python -m pip install -r requirements.txt numpy==2.3.5 Pillow==13.0.0
export OPENBLAS_NUM_THREADS=1 OMP_DYNAMIC=FALSE
python check_suite.py --workers 0
python build_native.py --serial
python check_suite.py --workers 1
python build_native.py
OMP_NUM_THREADS=1 python check_suite.py --workers 1
OMP_NUM_THREADS=8 python check_suite.py --workers 8
```

Use `--record filename.json` to save a successful result. The matrix checks local fixtures. Fresh upstream comparisons, the [Castle projection test](../selective/README.md#castle-projection-check) and machine-specific benchmarks run separately.

## Input and identity contract

[Tests](../../test_safeguards.py) cover visible and hidden instances. [Validation](../../validation.py) applies the following rules to the supported subset. It does not implement the entire upstream schema.

- Position and rotation have three finite components. Scale also accepts a single finite number. Zero, flat and mirrored scales are accepted; singular smooth transforms use zero normals and the individual orbit path. Extreme subnormal magnitudes and rounding-sensitive upstream RGB parity are not guaranteed. Supply actual booleans for visibility, caps, flat, doubleSided and castShadow.
- Colors accept `#rgb`, `#rrggbb`, six bare hex digits or a three-number RGB array in the 0–1 or 0–255 range. Specular is 0–2, shininess 1–256, emissive 0–10, metalness 0–1 and roughness 0–1 or null. Limits are inclusive. Validating a parameter gives no guarantee that the current renderer implements its visual effect.
- Box and plane dimensions, cylinder height, cone radius and height, and extrusion depth are 0.0001–1,000,000. Cylinder radii allow zero through 1,000,000. Use an integer from 3 through 512 for segments. The Python subset rejects fractional counts instead of rounding them. Profiles and extrusion outlines accept at most 20,000 pairs. Reject lathe expansions over 1,000,000 triangles before allocation. These are per-recipe bounds.
- A local mesh needs finite float32-representable vertices and valid indices. Hidden recipes undergo validation and can share the local cache while contributing no packed faces. Nonzero cap triangles must point outward. Keep degenerate apex slots in source order.
- The public document and material properties return copies. Local meshes and packed geometry are marked read-only. Use `edit_copy()` to begin an edit. Export `visible.report_rows()` for JSON when integer `1` and string `"1"` may coexist. The original `report()` remains a dictionary for Python callers.
