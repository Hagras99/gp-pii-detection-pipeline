# Evaluation methodology

## Reproducible runs and checkpoint verification

Use a committed Kaggle run for benchmark results and checkpoints. Interactive sessions are suitable for exploratory diagnostics. Record the code revision, model revision, dataset split and row manifest, seed, package versions, and tokenizer and decoder settings for each committed run.

Save the checkpoint, prediction manifest, and per-file SHA-256 hashes with the run output. After downloading the archive, verify its SHA-256 and the hashes of the individual files. Preserve a verified copy outside the runtime. Reload the saved checkpoint in a fresh process and compare its predicted span types and character offsets with the recorded outputs. Track verification in the original runtime, verification after download, and fresh-process prediction parity separately.

## Boundary checks

Run the converter and decoder regression tests before training. The balanced test checks 100 training rows each from ai4Privacy, Gretel, and Mishra with deterministic character offsets. It isolates the target conversion and span decoding from model quality. Set `PII_BOUNDARY_CORPUS` to the benchmark JSONL and `PII_BOUNDARY_INDEX` to the split index to include this check.

Use the production tokenizer and decoder for the small overfit checks. Part A compares decoded offsets with the original annotations on representable training rows. Part B adds all three datasets and checks canonical spans in the original text coordinates, with strict scores against the original annotations recorded separately. Use the original annotations for the primary benchmark score and report boundary-normalized scores as a secondary diagnostic.

The original Part B checkpoint reproduced all 50 recorded predictions in a fresh Kaggle process. The session ended before the archive was downloaded, so the checkpoint has no verified external copy. The tagged code and tests are available to recreate the check.
