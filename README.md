# erleben.github.io

Source for [Kenny Erleben's personal website](https://erleben.github.io/). The site is published with GitHub Pages from `docs/` and uses Jekyll for layouts and asset compilation.

## Repository structure

```text
docs/
├── _layouts/              Shared HTML layout
├── assets/                Styles, scripts, and images
├── pubs/                  Publication JSON and local resources
├── talks/                 Activity JSON and local resources
├── software/              Software-project JSON
├── schemas/               Canonical JSON Schemas
├── scripts/content.py     Content normalization, validation, and rendering
├── tests/                 Pipeline tests
└── *.html / index.md      Jekyll pages
```

The JSON records are the source of truth. `publications.html`, `bibliometrics.html`, `talks.html`, and `software.html` are generated files and must be committed with their source records.

## Python tooling with uv

The repository uses [uv](https://docs.astral.sh/uv/) for a reproducible Python environment. Python requirements and tool configuration live in `pyproject.toml`; exact versions are recorded in `uv.lock`.

```bash
uv sync --locked
```

Common commands:

```bash
# Validate JSON, local assets, and generated-page freshness
uv run python docs/scripts/content.py check

# Normalize JSON and regenerate all derived pages
uv run python docs/scripts/content.py normalize

# Regenerate pages without rewriting JSON
uv run python docs/scripts/content.py generate

# Run tests and lint
uv run python -m unittest discover -s docs/tests
uv run ruff check docs/scripts docs/tests
```

`normalize` is idempotent. It uses the canonical field order and formatting, converts legacy keys when encountered, validates local assets, and then regenerates every derived page. The tooling uses only the Python standard library; Ruff is the sole development dependency.

## Canonical publication JSON

```json
{
  "title": "Example paper.",
  "authors": ["First Author", "Kenny Erleben"],
  "venue": "Example Journal, volume 1",
  "year": 2026,
  "month": "November",
  "corresponding": true,
  "reviewed": true,
  "type": "journal",
  "icon": "example.png",
  "abstract": "Optional abstract.",
  "links": {
    "paper": ["example.pdf"],
    "doi": ["https://doi.org/10.example/example"],
    "code": ["https://github.com/example/project"]
  }
}
```

Every link value is an array, even when there is only one link. Local links are resolved relative to the JSON file. See `docs/schemas/` for the complete contracts and accepted publication types.

## Local Jekyll preview

Install the Ruby dependencies once, then serve the site:

```bash
cd docs
bundle install
bundle exec jekyll serve
```

Open <http://localhost:4000/>. To validate without running a server:

```bash
cd docs
bundle exec jekyll build --strict_front_matter
```

## Adding content

1. Add or edit the JSON record and its local resources.
2. Run `uv run python docs/scripts/content.py normalize` from the repository root.
3. Review the generated pages locally.
4. Run the tests and Jekyll build.
5. Commit the JSON, resources, and generated HTML together.

GitHub Actions repeats the Python validation, tests, linting, and Jekyll build for every pull request.

## Private media archive

Large videos, audio, and presentation files that are kept only as backups live
in the private `erleben-media-archive` repository and are managed with Git LFS.
Only media linked by the website belongs under `docs/`.

The content validator rejects unreferenced `.mp4`, `.m4v`, `.mov`, `.mp3`,
`.pptx`, and `.key` files under the published source. CI also enforces a
900,000 KiB generated-site budget so the deployment remains below the GitHub
Pages size limit.
