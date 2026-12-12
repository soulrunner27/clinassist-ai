# Making the offline model's diagnoses closer to the truth

The goal is a model whose diagnoses match **proven** illness, not guesses. Some fixes
need no training at all; some need your data; one is real fine-tuning. Do them in this
order: each step is cheaper, safer and easier to measure than the next.

> **Golden rule:** never judge a change by a few impressive answers. Judge it by a
> **score on cases the model has never seen** (the harness), before *and* after.

---

## Step 0 — Record ground truth (start today, costs nothing)

The model can only learn "the facts" if the facts are recorded.

1. For every case, fill **Final Diagnosis (confirmed by you)** at the bottom of the
   workspace once it is *proven*: a culture, smear, biopsy, imaging, a specific test
   (NS1, CBNAAT, troponin…), or a clear response to specific treatment on follow-up.
   - If it is not proven yet, leave it empty and come back later from **History**.
     An empty field is far better than a guess: guesses teach the model guesses.
2. Write the diagnosis specifically and consistently, for example "Falciparum malaria"
   rather than "fever". Autocomplete helps you reuse your own wording.
3. Enter the key results that proved it in Step 2 (lab tabs or notes). The model learns
   *why*, not just *what*.
4. Tick **History → Learning cases only** every week. These are the cases where your final
   diagnosis differed from the first impression, and the most valuable ones to read and
   to train on.

## Step 1 — Measure the model on *your* patients (needs ~50+ confirmed cases)

The 50 built-in test cases are synthetic textbook vignettes. Your OPD patients are the
real test.

```powershell
# 1. In the app: Settings → Export Training Data (JSONL)… → save e.g. Desktop\export.jsonl
# 2. Convert (stays on this PC; output goes to data\training, never uploaded):
.\.venv\Scripts\python.exe scripts\prepare_training_data.py "$env:USERPROFILE\Desktop\export.jsonl"
# 3. Score the model on your own cases:
.\.venv\Scripts\python.exe tests\harness_eval.py --vignettes data\training\my_vignettes
```

The report (`data\harness_report.md`) shows how often the AI's final suggestion matched
your confirmed diagnosis, and how often it correctly challenged a wrong first impression.
Re-run it after every change below; keep a change only if the score goes up.

## Step 2 — Improvements without training (largest gain for least effort)

| What | Why it helps | Effort |
|---|---|---|
| **Use the larger model** `medgemma2:26b` (Settings → Local model) on a PC with 24–32 GB RAM/VRAM | Bigger models reason better; usually the single biggest accuracy jump | Download only |
| **Give complete inputs**: vitals, key negatives ("no neck stiffness"), duration, exposure (travel, farm work, rain, food) | Most AI misses come from missing context, not from the model | Habit |
| **Local-disease prompt rule**: tell the model the practice setting (e.g. "rural India: always consider malaria, dengue, scrub typhus, leptospirosis, enteric fever and TB in fever") | Puts endemic diseases into the differential | One line in `src/ai/prompts.py`, then re-run the harness |
| **Few-shot examples**: add 5–10 of your best *learning cases* as worked examples in the prompt | Teaches style and local disease patterns without training | Small code change |
| **Guideline retrieval (RAG)**: store national treatment guidelines (ICMR / NCDC standard treatment workflows) locally and add the relevant paragraph to each prompt | Anchors answers to published criteria instead of memory | Medium project |

## Step 3 — Fine-tuning (only with 300–1000+ confirmed cases)

Fine-tuning adapts the model's weights using your confirmed cases. It is worth doing only
when Step 1 shows a stable baseline and you have enough proven cases. With fewer cases it
tends to memorise rather than learn, and can make the model *more* confident and *less*
accurate.

**What `prepare_training_data.py` already gives you:** `sft_train.jsonl` and
`sft_test.jsonl` in chat format: system prompt → the case exactly as you recorded it →
the confirmed diagnosis and a verdict on the working diagnosis. 20 % of cases are held out
permanently for testing, split by case code so a case never leaks into both sets.

**Recommended free toolchain** (all open source, runs on this PC's RTX 4060 8 GB for the
e4b model):
1. **Unsloth** (Apache-2.0) + QLoRA 4-bit: train a small LoRA adapter (rank 8–16, 1–3
   epochs, learning rate ≈ 1e-4 to 2e-4). Stop when the *test* loss stops falling.
2. Merge and export to **GGUF**, then load it into Ollama with a `Modelfile`
   (`FROM ./model.gguf`) as a new name, e.g. `ollama create medgemma2-mine -f Modelfile`.
3. Select `medgemma2-mine` in Settings, run **both** harnesses (synthetic 50 + your test
   split) and keep the new model only if it is better on both. The synthetic 50 checks
   that it has not forgotten red flags or anti-anchoring.

**Rules that keep training honest**
- Train only on cases with a *proven* final diagnosis (Step 0). Never train on the AI's
  own answers as if they were correct; that teaches it its own mistakes.
- Keep the test split untouched. Evaluating on training cases always looks perfect.
- Watch balance: if 40 % of your cases are viral fever, the model will over-call viral
  fever. Cap very common diagnoses or add more rare-but-dangerous ones.
- Re-check red-flag recall after every training run. A fine-tuned model must still list
  must-not-miss diagnoses.
- The base model's licence (MedGemma: Google *Health AI Developer Foundations* terms)
  allows adaptation for your own use; read it before sharing a fine-tuned model.

## Privacy while training

- The export contains **no names, phone numbers or addresses**: only age, sex and
  clinical text. It is still sensitive medical data. Keep it on this PC or an encrypted
  drive.
- Prefer training **on this PC**. Uploading to a free cloud notebook (e.g. Colab) means
  the data leaves your computer; do so only if your institution's rules allow it and only
  with de-identified text.
- Check free-text fields for names before exporting. The app removes phone numbers, IDs
  and dates of birth from saved phrases, but cannot recognise every name typed into notes.

## Realistic expectations

A model is an assistant, not an oracle. Even after training, test-proven diagnosis and
your examination remain the authority. The aims are fewer missed dangerous diagnoses
(red-flag recall), less anchoring, and a final suggestion that agrees with your
proven diagnosis more often, measured, not assumed.
