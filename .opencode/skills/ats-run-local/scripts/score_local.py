#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "torch>=2.2",
#     "transformers>=4.44",
#     "peft>=0.13",
#     "accelerate>=1.0",
#     "pypdf>=4.0",
# ]
# ///
"""Local, offline ATS scoring with a fine-tuned Mistral model (PyTorch).

Scores the résumé PDFs with the Hugging Face LoRA adapter
SlyGoblin/mistral_ATSscore_generation, a fine-tune of
mistralai/Mistral-7B-Instruct-v0.2 trained to emit an ATS score for a
résumé given a job description.

On Apple Silicon the model runs on the `mps` device (falling back to
CPU elsewhere). The 7B base model (~14 GB in fp16) is downloaded once
into the Hugging Face cache on first use.

Adapter quirk: it was saved with PEFT 0.8.2 from a double-wrapped
PeftModel, so its state-dict keys carry one extra `base_model.model.`
prefix and lack the adapter-name segment. Modern PEFT silently skips
those keys (bare base model, scores are noise) — this script remaps
and force-loads the weights, and aborts if any LoRA key fails to load.

Usage (run from the repository root):
    python3 .opencode/skills/ats-run-local/scripts/score_local.py            # all PDFs
    python3 .../score_local.py path/to/one.pdf                               # specific PDFs
    python3 .../score_local.py --jd job_description.txt                      # score against a JD

The adapter expects a résumé + job-description pair; without `--jd`
a generic senior Python backend job description is used.

Output: one formatted table row per résumé with the parsed 0-100 score
and the model's raw output. Raw text under /tmp/ats-run-local/. First
run provisions dependencies lazily with uv (PEP 723 metadata above).
"""

import argparse
import glob
import os
import re
import shutil
import subprocess
import sys

DEFAULT_JD = """Job Title: Senior Python Backend Software Engineer

We are looking for a Senior Python Software Engineer with 7+ years of
experience designing and delivering enterprise backend solutions on
high-traffic cloud platforms. Requirements: expert Python (Django,
Flask, SQLAlchemy, asyncio, Celery), advanced PostgreSQL, AWS
(Lambda, ECS/EKS, RDS), Docker, Terraform, CI/CD (CircleCI/Jenkins),
TDD with high test coverage, REST APIs, microservices, and agile
practices (Scrum, XP). Experience leading teams of engineers and
communicating with non-technical stakeholders is required."""


# --- lazy dependency bootstrap (uv) -----------------------------------------


def _bootstrap_dependencies():
    """Re-exec under `uv run` (bootstrapping uv if needed) when deps are absent."""
    try:
        import peft  # noqa: F401
        import pypdf  # noqa: F401
        import torch  # noqa: F401
        import transformers  # noqa: F401
        return
    except ImportError:
        pass

    uv = shutil.which("uv")
    if not uv:
        print("ats-run-local: uv not found — bootstrapping uv (one-time)...",
              file=sys.stderr)
        installer = "https://astral.sh/uv/install.sh"
        subprocess.run(f"curl -LsSf {installer} | sh", shell=True, check=True)
        uv = os.path.expanduser("~/.local/bin/uv")
        if not os.path.exists(uv):
            uv = shutil.which("uv")
        if not uv:
            sys.exit("ats-run-local: could not bootstrap uv; install it and re-run.")

    print("ats-run-local: installing torch/transformers/peft with uv "
          "(first run downloads several GB, one-time)...", file=sys.stderr)
    os.execvp(uv, [uv, "run", "--quiet", __file__, *sys.argv[1:]])


_bootstrap_dependencies()

import torch  # noqa: E402
from peft import PeftModel  # noqa: E402
from pypdf import PdfReader  # noqa: E402
from transformers import AutoModelForCausalLM, AutoTokenizer  # noqa: E402

OUT_DIR = "/tmp/ats-run-local"
ADAPTER = "SlyGoblin/mistral_ATSscore_generation"
BASE_MODEL = "mistralai/Mistral-7B-Instruct-v0.2"
MAX_RESUME_CHARS = 6000  # bound the prompt; the adapter was trained on short texts


def pick_device():
    """MPS on Apple Silicon, CUDA elsewhere, CPU as last resort."""
    if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
        return torch.device("mps")
    if torch.cuda.is_available():
        return torch.device("cuda")
    return torch.device("cpu")


def pdf_text(path):
    return "\n".join(page.extract_text() or "" for page in PdfReader(path).pages)


def label_for(pdf_path):
    base = os.path.basename(pdf_path)
    return (base.replace("Jean-Pierre.Chauvel.", "")
                .replace(".pdf", "")
                .replace(".español", " es").replace("español", "es"))


def load_model(device):
    print(f"ats-run-local: loading {BASE_MODEL} ({device.type}) — first run "
          f"downloads ~14 GB...", file=sys.stderr)
    model = AutoModelForCausalLM.from_pretrained(BASE_MODEL, dtype=torch.float16)
    model = PeftModel.from_pretrained(model, ADAPTER)
    _force_load_legacy_adapter(model)
    model = model.to(device).eval()
    tokenizer = AutoTokenizer.from_pretrained(BASE_MODEL)
    return model, tokenizer


def _force_load_legacy_adapter(peft_model):
    """Force-load the adapter's LoRA weights saved in the old PEFT format.

    The adapter was saved with PEFT 0.8.2 from a double-wrapped PeftModel,
    so its state-dict keys carry one extra `base_model.model.` prefix and
    lack the adapter-name (`.default`) segment. Current PEFT warns that
    every lora key is missing and silently runs the bare base model.
    Remap the keys and load the weights explicitly, then verify.
    """
    from huggingface_hub import hf_hub_download
    from peft.utils import set_peft_model_state_dict
    from safetensors.torch import load_file

    adapter_file = hf_hub_download(ADAPTER, "adapter_model.safetensors")
    state = load_file(adapter_file)
    remapped = {}
    for key, tensor in state.items():
        # 'base_model.model.base_model.model.model.layers.X.<attn>.lora_Y.weight'
        #   -> 'base_model.model.model.layers.X.<attn>.lora_Y.default.weight'
        if key.startswith("base_model.model."):
            key = key[len("base_model.model."):]
        for tag in ("lora_A", "lora_B"):
            key = key.replace(f".{tag}.weight", f".{tag}.default.weight")
        remapped[key] = tensor
    result = set_peft_model_state_dict(peft_model, remapped, adapter_name="default")
    bad = ([k for k in getattr(result, "missing_keys", []) if "lora" in k] +
           [k for k in getattr(result, "unexpected_keys", []) if "lora" in k])
    if bad:
        sys.exit("ats-run-local: LoRA weights failed to load — refusing to "
                 f"score with an unadapted model ({len(bad)} keys).")
    # verify a known weight actually took the remapped value
    ckpt_key = ("base_model.model.base_model.model.model.layers.0."
                "self_attn.q_proj.lora_A.weight")
    live_key = ("base_model.model.model.layers.0.self_attn.q_proj"
                ".lora_A.default.weight")
    probe_tensor = state[ckpt_key]
    live = dict(peft_model.named_parameters())[live_key]
    if not torch.equal(live.detach().cpu(), probe_tensor.to(live.dtype).cpu()):
        sys.exit("ats-run-local: LoRA weights did not land in the model — aborting.")
    print("ats-run-local: legacy-format adapter weights loaded and verified.",
          file=sys.stderr)


def score_resume(model, tokenizer, device, resume_text, jd):
    prompt = (f"Job description:\n{jd}\n\n"
              f"Resume:\n{resume_text[:MAX_RESUME_CHARS]}\n\n"
              "What ATS score (0-100) does this resume get for the job "
              "description above? Answer with the score and a short "
              "justification.")
    text = tokenizer.apply_chat_template(
        [{"role": "user", "content": prompt}],
        add_generation_prompt=True, tokenize=False)
    inputs = tokenizer(text, return_tensors="pt")
    inputs = {k: v.to(device) for k, v in inputs.items()}
    with torch.no_grad():
        out = model.generate(
            **inputs, max_new_tokens=512, do_sample=False,
            eos_token_id=tokenizer.eos_token_id,
            pad_token_id=tokenizer.eos_token_id)
    answer = tokenizer.decode(out[0][inputs["input_ids"].shape[1]:],
                              skip_special_tokens=True).strip()
    m = re.search(r"\b(\d{1,3})\b", answer)
    score = int(m.group(1)) if m and 0 <= int(m.group(1)) <= 100 else None
    return score, " ".join(answer.split())


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("pdfs", nargs="*", help="resume PDFs (default: all in repo root)")
    ap.add_argument("--jd", help="job description: a file path or literal text")
    args = ap.parse_args()

    if args.jd:
        jd = open(args.jd).read() if os.path.exists(args.jd) else args.jd
    else:
        jd = DEFAULT_JD

    pdfs = args.pdfs or sorted(glob.glob("*.pdf"))
    if not pdfs:
        sys.exit("ats-run-local: no PDFs found — run `make` first.")

    device = pick_device()
    print(f"ats-run-local: device = {device.type}", file=sys.stderr)
    model, tokenizer = load_model(device)

    os.makedirs(OUT_DIR, exist_ok=True)
    rows = []
    for pdf in pdfs:
        text = pdf_text(pdf)
        score, raw = score_resume(model, tokenizer, device, text, jd)
        raw_path = os.path.join(OUT_DIR,
                                "ats-run-local-" + os.path.basename(pdf) + ".txt")
        with open(raw_path, "w") as f:
            f.write(raw)
        rows.append((label_for(pdf), score, raw))

    print("\nLOCAL MODEL ATS SCORES  (SlyGoblin/mistral_ATSscore_generation,"
          f" {device.type})")
    print("─" * 78)
    print(f'{"Resume":<16}{"Score":>6}  Model output')
    print("─" * 78)
    for label, score, raw in rows:
        s = str(score) if score is not None else "parse-fail"
        print(f"{label:<16}{s:>6}  {raw[:78]}")
    print("─" * 78)


if __name__ == "__main__":
    main()
