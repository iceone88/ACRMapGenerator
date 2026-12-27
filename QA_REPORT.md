# QA summary

| Check | Result |
|---|---|
| Python compileall over bundled Python sources | PASS |
| JavaScript `node --check` | PASS |
| JSON parsing for bundled JSON files | PASS |
| Pydantic validation of 14 selectable tree families | PASS |
| Tree family -> registered mesh-name consistency (104 unique IDs) | PASS |
| Full pytest suite | NOT RUN (upload is a partial source bundle, not a complete checkout) |
| C# build | NOT RUN (.NET SDK unavailable) |
| Fly Banner mesh registration | NOT FOUND in checked repository asset catalogue; deliberately not fabricated |
