# Public edition verification

Checked on 3 December 2026.

- Backend suite: 150 tests passed.
- Frontend suite: 23 tests passed.
- Frontend production build: passed with Node.js 22.
- Renderer label-layout checks: passed.
- Additional seed/import checks: passed, including preserving a user-edited demo title on repeat seeding.
- Clean-checkout dependency installation: locked Python and frontend dependencies installed into independent environments.
- Fresh database migrations: applied through Alembic head in the isolated showcase workspace.
- Real application services created and approved a poster and six-slide carousel, then exported PNGs and a six-page PDF without external AI calls.
- All exported artwork, PDF pages and three demo screenshots were visually inspected. Examples are explicitly fictional.
- Selected source files were checked for personal machine paths, private project references, email addresses and common credential formats; none were found.
- Image metadata was inspected; bundled mascot images were re-encoded without source metadata. The PDF contains no author, embedded files or JavaScript.
- Private databases, uploads, local configuration, agent instructions and internal planning documents are excluded. Only explicitly selected assets are tracked under `data/`.

The application tests use controlled providers. These checks do not establish live-model writing or illustration quality. This public edition is a separate snapshot; updates from the private working project require another reviewed transfer.
