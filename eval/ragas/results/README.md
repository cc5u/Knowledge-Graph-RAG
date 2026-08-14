# Curated experiment results

Store reviewed compact outputs in an architecture-specific directory:

```text
results/
├── architecture1/
│   ├── README.md
│   ├── experiment_summary.json
│   ├── ragas_summary.json
│   └── ragas_scores.csv
└── architecture2/
    ├── README.md
    ├── experiment_summary.json
    ├── ragas_summary.json
    └── ragas_scores.csv
```

Each architecture README should record the Git commit, generation/embedding/judge
models, question set, run command, run date, and relevant hardware. Large raw
traces and regeneratable pipeline output belong under the ignored root `output/`
directory or in an external archive, not in Git.
