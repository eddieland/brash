"""Sphinx configuration for the documentation Read the Docs builds: the README, and the API a project's codemod uses."""

import os
from importlib.metadata import metadata
from importlib.metadata import version as package_version
from pathlib import Path

project = "brash"
author = "eddieland"
project_copyright = "2026, eddie.land"

# The installed package's version, which comes from the latest `v*` tag. A build between two tags gives a dev version,
# such as 0.3.2.dev4. The part after `+` is the commit, which the page does not need.
release = package_version(project).partition("+")[0]
version = ".".join(release.split(".")[:2])

extensions = [
    # The first page is the README, and the changelog page CHANGELOG.md, both Markdown.
    "myst_parser",
    "sphinx.ext.autodoc",
    "sphinx.ext.intersphinx",
    # Google docstrings.
    "sphinx.ext.napoleon",
    "sphinx.ext.viewcode",
    "sphinx_copybutton",
    "sphinx_llms_txt",
    "sphinxext.opengraph",
]

# The sidebar shows the version, so a reader knows which release the page describes. The logo is docs/logo.png, once
# there is one.
html_theme = "furo"
html_title = f"{project} {release}"
html_logo = "logo.png" if (Path(__file__).parent / "logo.png").exists() else None
html_theme_options = {
    "source_repository": "https://github.com/eddieland/brash",
    "source_branch": "main",
    "source_directory": "docs/",
}

# Read the Docs serves each version at /<language>/<version>/ and gives its URL here. sphinx-llms-txt and OpenGraph
# write absolute links from it. A local build uses the URL of the stable version.
html_baseurl = os.environ.get("READTHEDOCS_CANONICAL_URL", "https://brash.readthedocs.io/en/stable/")
ogp_site_url = html_baseurl
# The README may open with a logo or badges, so llms.txt takes the summary from the package metadata.
llms_txt_summary = metadata(project)["Summary"]

intersphinx_mapping = {
    "python": ("https://docs.python.org/3", None),
}

# The docstrings are written for a reader of the source, where `name` is code.
default_role = "code"
autodoc_member_order = "bysource"
autodoc_typehints = "description"
napoleon_google_docstring = True
napoleon_numpy_docstring = False

# An anchor for each heading of the README and the changelog, so a link to a section resolves.
myst_heading_anchors = 3
# A `:::` directive, which rumdl leaves as it is where it would give a bare code fence a language.
myst_enable_extensions = ["colon_fence"]
