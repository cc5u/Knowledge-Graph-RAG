# Evaluation workspace

Evaluation code is separated from the production Architecture 2 application:

- `RAG/`: the application team's current RAG evaluation.
- `gold_clustering/`: entity-resolution gold-label evaluation.
- `scalability/`: indexing and scalability measurements.
- `ragas/`: controlled vector-versus-hybrid RAGAS experiments.
- `architecture1/`: isolated Architecture 1 reference implementation.

Runtime output, source corpora, databases, caches, and model artifacts are not
part of this directory's tracked interface. See each subdirectory README for its
input contract and reproducibility commands.
