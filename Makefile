## Makefile for building the resume PDFs from LaTeX sources.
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
