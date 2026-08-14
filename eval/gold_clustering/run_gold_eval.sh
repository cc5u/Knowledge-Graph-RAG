#!/usr/bin/env bash
# Reproduces the gold-clustering eval end-to-end. Run from the repo root.
#
# Prerequisites: eval/scalability/check_scalability.py (or the API) has already been run inside the
# container, so output/entity_resolution/resolved_entities.json exists there.
#
# Step 4 is manual and NOT scripted here: hand-review the template and assign each row's
# `term` (see generate_gold_labeling_template.py's docstring). This script only automates the
# steps around it.
set -euo pipefail

CONTAINER=ece1508-rag-worker-1

# 1. Push the template generator into the running container (only needed if the image
#    predates this script) and run it — reads output/extractor + resolved_entities.json,
#    writes eval/gold_clustering/gold_labeling_template.csv inside the container.
docker cp eval/gold_clustering/generate_gold_labeling_template.py "$CONTAINER":/app/eval/gold_clustering/generate_gold_labeling_template.py
docker exec "$CONTAINER" python eval/gold_clustering/generate_gold_labeling_template.py

# 2. Pull the template and the predicted manifest out to the host.
docker cp "$CONTAINER":/app/eval/gold_clustering/gold_labeling_template.csv eval/gold_clustering/gold_labeling_template.csv
docker cp "$CONTAINER":/app/output/entity_resolution/resolved_entities.json eval/gold_clustering/resolved_entities.json

# 3. (optional) Narrow eval/gold_clustering/gold_labeling_template.csv to a manageable sample before labeling
#    it by hand — the full corpus can run into the hundreds of notes. See gold_sample_working.csv
#    for how the checked-in sample was chosen (all multi-member predicted-entity groups plus a
#    spread of singletons, per chapter).

# 4. MANUAL: review each sampled row's `term` column, save as eval/gold_clustering/gold_labels.csv.
#    (build_gold_labels.py shows how the checked-in gold_labels.csv was produced from
#    gold_sample_working.csv, if you want to redo or extend it.)

# 5. Score the predicted clustering + relations against the gold labels.
python eval/gold_clustering/evaluate_gold_entities.py --manifest eval/gold_clustering/resolved_entities.json --gold eval/gold_clustering/gold_labels.csv
