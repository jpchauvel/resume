## Makefile for building the resume PDFs from LaTeX sources.
## Copyright (C) 2026 Jean-Pierre Chauvel <jean.pierre@chauvel.org>
##
## This program is free software: you can redistribute it and/or modify
## it under the terms of the GNU General Public License as published by
## the Free Software Foundation, either version 3 of the License, or
## (at your option) any later version.
##
## This program is distributed in the hope that it will be useful,
## but WITHOUT ANY WARRANTY; without even the implied warranty of
## MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
## GNU General Public License for more details.
##
## You should have received a copy of the GNU General Public License
## along with this program.  If not, see <https://www.gnu.org/licenses/>.
##
## Usage:
##   make          build all PDFs
##   make <file>   build a single PDF, e.g. make Jean-Pierre.Chauvel.Resume.ats.pdf
##   make clean    remove intermediate LaTeX build artifacts (keeps PDFs)
##   make distclean  remove intermediate artifacts AND generated PDFs

TEX     := pdflatex
FLAGS   := -interaction=nonstopmode -halt-on-error
SRCS    := $(wildcard *.tex)
PDFS    := $(SRCS:.tex=.pdf)

# Intermediate files produced by pdflatex/hyperref (removed by clean)
AUX     := $(SRCS:.tex=.aux)
LOGS    := $(SRCS:.tex=.log)
OUTS    := $(SRCS:.tex=.out)
JUNK    := $(AUX) $(LOGS) $(OUTS) \
           $(SRCS:.tex=.toc) $(SRCS:.tex=.lof) $(SRCS:.tex=.lot) \
           $(SRCS:.tex=.fls) $(SRCS:.tex=.fdb_latexmk) \
           $(SRCS:.tex=.synctex.gz) $(SRCS:.tex=.blg) $(SRCS:.tex=.bbl)

.PHONY: all clean distclean help

all: $(PDFS)

help:
	@echo "Targets:"
	@echo "  all         build every PDF (default)"
	@echo "  clean       delete LaTeX intermediate files, keep PDFs"
	@echo "  distclean   delete intermediate files and generated PDFs"

# Two passes per document so hyperref and internal references settle.
%.pdf: %.tex
	$(TEX) $(FLAGS) $<
	$(TEX) $(FLAGS) $<

clean:
	rm -f $(JUNK)
	@echo "Intermediate files removed."

distclean: clean
	rm -f $(PDFS)
	@echo "Intermediate files and PDFs removed."
