### Fixed — the lint checks now run the ruff version we pin (#1081)

- Runtime Lint and the publish workflow's lint job installed a literal `ruff==0.15.6`, while `AINDY/requirements.txt` had moved to 0.17.7. A green lint check on a ruff bump therefore said nothing about the new version. Both jobs now read the pin from `requirements.txt`, and `test_dependency_pin_agreement.py` fails if a workflow repeats a ruff version. The tree passes 0.17.7 with no code change.
