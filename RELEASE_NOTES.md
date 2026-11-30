GEO-INFER 0.5.0 is a licensing release.

## License

From v0.5.0 on, GEO-INFER is licensed under the **GNU Affero General Public License v3.0 only** (`AGPL-3.0-only`). It is copyright (C) 2025-2026 Daniel Ari Friedman. The full text is in [`LICENSE`](https://github.com/ActiveInferenceInstitute/GEO_INFER/blob/v0.5.0/LICENSE).

- **Version boundary.** Releases up to and including **v0.4.0** remain available under CC BY-NC-SA 4.0. AGPL-3.0-only applies from **v0.5.0** forward.
- **Commercial use** is now permitted.
- **Network use.** If you modify GEO-INFER and make the modified version available to users over a network, AGPL-3.0 section 13 requires offering those users its Corresponding Source.
- **Third-party material** keeps its own terms. It is listed in [`NOTICE`](https://github.com/ActiveInferenceInstitute/GEO_INFER/blob/v0.5.0/NOTICE) and mapped path by path in [`REUSE.toml`](https://github.com/ActiveInferenceInstitute/GEO_INFER/blob/v0.5.0/REUSE.toml). The repository passes REUSE 3.3 `reuse lint`, and licence texts are in `LICENSES/`.
  - SRAI documentation snapshot: Apache-2.0 AND BSD-2-Clause.
  - Cascadia Bioregion Boundary data by Aquila Flower: CC BY-NC-SA 4.0, the publisher's licence.
  - USGS (tectonics, watersheds, volcanoes, NHDPlus HR) and U.S. Census Bureau TIGER/Line data: U.S. Government works, public domain.

## Changed

- The root and all 45 module `pyproject.toml` files declare `license = "AGPL-3.0-only"` (PEP 639). The GEO-INFER-SPACE and GEO-INFER-TIME wheels ship the AGPL text as `License-File`.
- Runtime `__license__` values, OpenAPI licence objects, `CITATION.cff`, the `.aii` sidecar, the generated READMEs (new License section and badge) and the manuscript config name AGPL-3.0-only.
- Version is 0.5.0 across the workspace. `.github/companion-releases.json` targets 0.5.0 with the same published companions: GNN 5.0.1 and FEP_Formal 2.1.0.
- This release also carries the previously unreleased **Security** and **Maintenance** entries in [`CHANGELOG.md`](https://github.com/ActiveInferenceInstitute/GEO_INFER/blob/v0.5.0/CHANGELOG.md):
  - REST 401 challenges in ECON, COMMS and SEC.
  - The COMMS authentication repair.
  - pymdp 1.0.5.
  - The GNN pin-reader adoption.

## Known limits

- The committed module preview cards under `GEO-INFER-INTRA/docs/modules/previews/` still print the old "CC BY-NC-SA 4.0" label. Their producer now emits AGPL-3.0-only. Regenerating them also re-baselines unrelated preview drift and the DOCS-01 browser-verification receipt, so that is left for a separate change. The files themselves are covered by AGPL-3.0-only through `REUSE.toml`.

**Full changelog:** https://github.com/ActiveInferenceInstitute/GEO_INFER/compare/v0.4.0...v0.5.0

## Release files

- 45 module wheels (Python 3.12 build), each declaring `License-Expression: AGPL-3.0-only`. All 45 installed in an isolated environment and imported successfully.
- `GEO-INFER-0.5.0-source.zip`: the exact Git source tree.
- `CITATION.cff`, `LICENSE` and `NOTICE`.
- `SOURCE_IDENTITY.json`: commit, tree, version and the companion record.
- `VERIFICATION.json`: the checks run for this release and their limits.
- `CHECKSUMS.txt`: SHA-256 for every other file.

Verification is scoped to this licensing release. It did not renew the full local publication build, the scientific interpreter matrices, operation profiles, GPU execution or the manuscript, so no PDF is attached. `VERIFICATION.json` lists these limits. Hosted CI did not run for this change; all checks ran locally.
