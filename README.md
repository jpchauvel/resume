Jean-Pierre Chauvel's Résumé
============================

My LaTeX résumés and CVs. The English variants use the
[moderncv](https://github.com/moderncv/moderncv) LaTeX package; the
ATS-native variant uses plain LaTeX (`article` class) for maximum
parser compatibility.

Documents
---------

| File | Description | Pages |
|------|-------------|-------|
| `Jean-Pierre.Chauvel.Resume.tex` | English résumé, short version | 4 |
| `Jean-Pierre.Chauvel.Resume.full.tex` | English résumé, full version | 9 |
| `Jean-Pierre.Chauvel.Resume.ats.tex` | English résumé, ATS-native 2-page condensed version | 2 |
| `Jean-Pierre.Chauvel.CV.español.tex` | Spanish CV, short version | 6 |
| `Jean-Pierre.Chauvel.CV.español.full.tex` | Spanish CV, full version | 10 |

Pre-built PDFs are included in the repository and kept in sync with the
sources. The ATS-native variant was validated against automated ATS
scoring engines (93/100, "Excellent") and typeset to parse cleanly:
no hyphenation, no icon glyphs, no font expansion, standard section
headers, and title-first entry format.

Building
--------

A `Makefile` is provided. All targets build each document with two
`pdflatex` passes so cross-references and hyperlinks settle.

```bash
make            # build every PDF
make Jean-Pierre.Chauvel.Resume.ats.pdf   # build a single PDF
make clean      # remove intermediate files (.aux, .log, .out, ...), keep PDFs
make distclean  # also remove the generated PDFs
make help       # list targets
```

Requirements
------------

Any TeX distribution from roughly TeX Live 2020 onwards works. The
documents need: `moderncv`, `fontawesome5`, `microtype`, `titlesec`,
`enumitem`, `geometry`, and `hyperref` — all included in a full
TeX Live install.

### macOS (Homebrew)

```bash
brew install --cask mactex        # full TeX Live (large download)
# or, for a lighter install with on-demand packages:
brew install --cask basictex
```

If you use BasicTeX, install the extra packages once with:

```bash
sudo tlmgr update --self
sudo tlmgr install moderncv fontawesome5 titlesec enumitem collection-fontsrecommended
```

<details>
<summary>macOS (MacPorts) — legacy instructions</summary>

```bash
sudo port install texlive +full
```

</details>

### Linux (Debian/Ubuntu, apt)

```bash
sudo apt update
sudo apt install texlive-full        # everything, large download
```

or a leaner set that covers these documents:

```bash
sudo apt install texlive-latex-extra texlive-fonts-extra texlive-fonts-recommended texlive-science
```

### Linux (Fedora, dnf)

```bash
sudo dnf install texlive-scheme-full
```

### Linux (Arch, pacman)

```bash
sudo pacman -S texlive-basic texlive-latexextra texlive-fontsextra
```

### Verify the toolchain

```bash
pdflatex --version
kpsewhich moderncv.cls   # should print a path
```

Then build everything with `make` as shown above.

License
-------

This project is licensed under the **GNU General Public License v3.0**
(GPL-3.0) — see the [LICENSE](LICENSE) file for the full license text.

Résumé content Copyright © 2016-2026 Jean-Pierre Chauvel
&lt;jean.pierre@chauvel.org&gt;.

In short: you are free to copy, redistribute, and adapt this material,
provided you credit the original author, license your derivative works
under GPL-3.0 as well, and make the corresponding sources (the LaTeX
files) available. This repository's Makefile and documentation are also
released under GPL-3.0.

Note that the [moderncv](https://github.com/moderncv/moderncv) LaTeX
class this project builds upon is distributed separately under the
LPPL license.
