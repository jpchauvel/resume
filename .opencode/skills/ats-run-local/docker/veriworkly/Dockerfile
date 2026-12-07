# VeriWorkly ATS Engine CLI — FLOSS, MIT.
# https://github.com/VeriWorkly/ats-engine (npm: @veriworkly/ats-engine)
#
# Pinned to 0.22.0 (the version the upstream GitHub Action ships by default),
# with the optional PDF/DOCX readers installed as the engine README prescribes.
FROM node:22-alpine

RUN npm install --global \
      @veriworkly/ats-engine@0.22.0 \
      pdf-parse@2.4.5 \
      pdfjs-dist@5.4.296 \
      mammoth \
 && npm cache clean --force

WORKDIR /work
ENTRYPOINT ["ats-engine"]
CMD ["--help"]
