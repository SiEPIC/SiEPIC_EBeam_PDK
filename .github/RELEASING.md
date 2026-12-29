# Releasing SiEPIC_EBeam_PDK

After merging this change, open Actions > Create SiEPIC Release > Run workflow on the default branch. Select patch/minor/major. Leave preview enabled first: it computes the next version from metadata, Git tags and PyPI, updates the temporary checkout, builds and validates the distributions, and runs the layout tests on Python 3.10 and 3.11. Disable preview for the real release. The workflow commits only the version files, atomically pushes the branch and annotated tag, creates a GitHub release with generated notes, then dispatches Upload Python Package on that tag.

The publishing workflow validates the tag and package metadata and tests the tagged checkout. PyPI and KLayout Salt run independently after validation.

PyPI authentication: the default is the existing PYPI_API_TOKEN secret. Previous publishing jobs returned HTTP 403, so the token may need replacement. To migrate to Trusted Publishing, register the GitHub owner SiEPIC, repository SiEPIC_EBeam_PDK, workflow python-publish.yml, environment pypi in the PyPI project's publishing settings. Configure the GitHub pypi environment to permit release tags, and set repository Actions variable PYPI_TRUSTED_PUBLISHING to true only after registering the publisher. Revoke the old token after a successful trusted publish.

If the bot cannot push to the default branch, the atomic push fails without changing either ref. Do not disable branch protection merely to make releases work. If a tag is pushed but release creation fails, create the release from that tag; if dispatch fails, manually dispatch Upload Python Package on the existing release tag. Retry only failed publishing jobs, checking whether PyPI already accepted any files. Do not force-retag or rerun Create SiEPIC Release to recover an existing release. Salt HTTP success does not guarantee final registration.

Only ordinary three-part stable versions are supported. The build fails closed if PyPI is unavailable. Run local version tests with Python 3.11+: python .github/scripts/test_bump_version.py.
