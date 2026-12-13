# Grammar Review

A local Flask application for English grammatical error detection and correction. It combines hand-written grammar rules with contextual substitutions estimated from the BEA-2019 W&I+LOCNESS training data.

## Install and run

Use Python 3.10 or newer. From this directory, run:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

On Windows PowerShell, use `.venv\Scripts\Activate.ps1` to activate the environment.

If the archive is missing from data/, download **W&I+LOCNESS v2.1** from the [official BEA-2019 data page](https://www.cl.cam.ac.uk/research/nl/bea2019st/) and review the corpus licences. Save the archive as `data/wi+locness_v2.1.bea19.tar.gz`. The combined development file and the A, B and C training files are already in the archive, so extraction is optional.

```bash
python corpus_model.py data/wi+locness_v2.1.bea19.tar.gz
python -m flask --app app run
```

Open [Grammar Review](http://127.0.0.1:5000/). Generate the contextual model before starting Flask to match the reported configuration. Without that model file, the application uses the built-in rules. Grammar checks run locally.

## Demonstration

Paste this paragraph and click **Check Grammar**:

> Each student have submitted the report. I have seen him yesterday. I am interested on NLP. The students completed their assignments.

The proposed edits are **have → has**, **I have seen → I saw**, and **on → in**. The final sentence has no suggested edits. Try **I have seen him before.** alongside the version with *yesterday* to show how the time expression affects the correction.

```bash
curl -sS -X POST http://127.0.0.1:5000/correct \
  -H 'Content-Type: application/json' \
  --data '{"text":"She go to college every day. They was playing cricket."}'
```

The response includes the original and corrected document, per-sentence results, categories, explanations, and zero-based half-open Unicode code-point spans within each original and corrected sentence. Missing or invalid text returns JSON with HTTP 400, an oversized request body returns 413, and other content types return 415.

## Reproduce the evaluation

```bash
python evaluate.py data/wi+locness_v2.1.bea19.tar.gz
```

The evaluation compares both configurations on 47 sampled development items and 12 diagnostic items. The training script reads only the official A, B and C training files. The evaluation reports exact match, micro edit precision and recall, F₀.₅, and the proportion of controls edited.

- [Technical report](Grammar_Error_Correction_Report.docx)
- [Per-item BEA outcomes](evaluation/bea_outcomes.csv) and [aggregate metrics](evaluation/metrics.json)
- [Diagnostic predictions](evaluation/diagnostic_predictions.csv)
- [Desktop screenshot](screenshots/desktop.png) and [mobile screenshot](screenshots/mobile.png)

The BEA outcomes identify rows by their one-based M2 block number and omit learner text. The downloaded archive and generated contextual rules are local setup files.
