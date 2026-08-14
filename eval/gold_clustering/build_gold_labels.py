"""One-off script that applies the hand-reviewed term assignments (see the conversation that
produced eval/gold_clustering/gold_labels.csv) to eval/gold_clustering/gold_sample_working.csv and writes
eval/gold_clustering/gold_labels.csv. Not part of the reusable eval tooling --
eval/gold_clustering/generate_gold_labeling_template.py is the reusable template generator;
this script just materializes one particular manual review pass.
"""

import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parent

TERMS: dict[str, str] = {
    # --- CH2 ---
    "418354a23b2df462-003-00": "Naive Bayes: Historical Origin",
    "418354a23b2df462-007-01": "Naive Bayes: Conditional Independence Definition",
    "418354a23b2df462-003-03": "Supervised Learning Objective: Classifier from Data",
    "418354a23b2df462-004-00": "Discriminative Model Definition (P(y|x))",
    "9e7bcc71cb2430f3-013-02": "Discriminative Model Definition (P(y|x))",
    "9e7bcc71cb2430f3-013-03": "Discriminative Model Definition (P(y|x))",
    "9e7bcc71cb2430f3-027-03": "Discriminative Model Definition (P(y|x))",
    "418354a23b2df462-006-00": "Generative Model Definition (P(x|y), P(y))",
    "418354a23b2df462-006-02": "Generative Modeling: Zero-Numerator Estimation Problem",
    "418354a23b2df462-019-02": "Generative Model Definition (P(x|y), P(y))",
    "418354a23b2df462-020-00": "Generative vs Discriminative: Two-Pixel Worked Example",
    "f965fc9b26af6b71-025-00": "Generative Model Definition (P(x|y), P(y))",
    "418354a23b2df462-006-03": "Naive Bayes: Conditional Independence Definition",
    "418354a23b2df462-007-00": "Naive Bayes: Conditional Independence Definition",
    "418354a23b2df462-014-00": "Naive Bayes: Probability Estimation by Counting (Example)",
    "418354a23b2df462-019-01": "Naive Bayes: Probability Estimation by Counting (Example)",
    "418354a23b2df462-022-00": "Naive Bayes: Classification via Posterior Comparison",
    "418354a23b2df462-012-00": "Generative vs Discriminative: Two-Pixel Worked Example",
    "418354a23b2df462-017-02": "Generative vs Discriminative: Two-Pixel Worked Example",
    "418354a23b2df462-021-00": "Generative vs Discriminative: Two-Pixel Worked Example",
    "418354a23b2df462-003-01": "Cat/Dog Image Classification Setup",
    "418354a23b2df462-007-02": "Tabular Data Matrix Representation",
    "418354a23b2df462-023-04": "Textual Metadata for Image Identification",
    "9e7bcc71cb2430f3-007-00": "Regression Hypothesis Function",
    "9e7bcc71cb2430f3-013-00": "Parameterized Model Hypothesis for Distribution Approximation",
    "9e7bcc71cb2430f3-024-01": "Parameterized Model Hypothesis for Distribution Approximation",
    "f965fc9b26af6b71-002-01": "Text as Linguistic Modality",
    "f965fc9b26af6b71-008-02": "Low-Resolution Bitmap Image Example",
    "f965fc9b26af6b71-011-02": "Data Space vs Modeling Distribution",
    "f965fc9b26af6b71-018-00": "Non-uniform Pixel Probability Distribution",
    # --- CH3 ---
    "0d7ce58128fff9cd-003-01": "Normalization Axiom of Probability Distributions",
    "0d7ce58128fff9cd-005-02": "Partition Function Z (Normalization Constant)",
    "0d7ce58128fff9cd-009-01": "Partition Function Z (Normalization Constant)",
    "0d7ce58128fff9cd-004-00": "Boltzmann/Energy-Based Distribution Definition (exp(-energy)/Z)",
    "0d7ce58128fff9cd-004-03": "Boltzmann/Energy-Based Distribution Definition (exp(-energy)/Z)",
    "0d7ce58128fff9cd-005-03": "Boltzmann/Energy-Based Distribution Definition (exp(-energy)/Z)",
    "0d7ce58128fff9cd-007-02": "Temperature Parameter in Boltzmann/EBM Distribution",
    "0d7ce58128fff9cd-061-00": "Boltzmann/Energy-Based Distribution Definition (exp(-energy)/Z)",
    "4e8fdd91177af119-002-03": "Boltzmann/Energy-Based Distribution Definition (exp(-energy)/Z)",
    "0d7ce58128fff9cd-004-01": "Temperature Parameter in Boltzmann/EBM Distribution",
    "0d7ce58128fff9cd-018-05": "Temperature Parameter in Boltzmann/EBM Distribution",
    "0d7ce58128fff9cd-004-02": "Partition Function Z (Normalization Constant)",
    "0d7ce58128fff9cd-005-01": "Partition Function Z (Normalization Constant)",
    "0d7ce58128fff9cd-007-01": "Partition Function Z (Normalization Constant)",
    "0d7ce58128fff9cd-007-00": "Boltzmann Distribution Definition (Thermal Equilibrium)",
    "0d7ce58128fff9cd-008-00": "Boltzmann Distribution Definition (Thermal Equilibrium)",
    "0d7ce58128fff9cd-009-00": "Energy Function f_w(x) (General Definition)",
    "0d7ce58128fff9cd-046-01": "Boltzmann Machine Energy Function (Quadratic Form -W x^T x)",
    "0d7ce58128fff9cd-008-01": "Energy Function f_w(x) (General Definition)",
    "0d7ce58128fff9cd-016-01": "Boltzmann Machines as a Class of EBMs",
    "0d7ce58128fff9cd-018-01": "Boltzmann Machine Energy Function (Quadratic Form -W x^T x)",
    "0d7ce58128fff9cd-018-03": "Boltzmann Machine Weight Matrix Symmetry",
    "0d7ce58128fff9cd-018-07": "Boltzmann Machines as a Class of EBMs",
    "0d7ce58128fff9cd-018-08": "Energy Function f_w(x) (General Definition)",
    "0d7ce58128fff9cd-020-02": "Boltzmann Machine: Non-Binary Discrete Data Extension",
    "0d7ce58128fff9cd-046-02": "Boltzmann Machine Weight Matrix Symmetry",
    "0d7ce58128fff9cd-003-00": "Non-negativity Axiom of Probability Distributions",
    "0d7ce58128fff9cd-039-00": "MCMC Markov Chain Convergence",
    "0d7ce58128fff9cd-060-00": "EBM Generation: Contrastive Sampling Limitation",
    "4e8fdd91177af119-025-02": "Autoregressive Generation: High-Resolution Computational Cost",
    "4e8fdd91177af119-041-02": "Autoregressive Generation: Softmax Output Normalization",
    "4e8fdd91177af119-062-01": "Autoregressive LSTM: Zero Initial Hidden State",
    "7f0a596d7687484c-005-00": "Binary Variable Sampling via Thresholding",
    "7f0a596d7687484c-024-00": "Model-Parameter-Dependent Estimate",
    "ac247fdc70e1828a-011-00": "Non-Uniqueness of Latent Space Representations",
    "ac247fdc70e1828a-034-02": "MLE Gradient: Inverse Jacobian Determinant Complexity",
    # --- CH6 ---
    "0ed335b1e24597a7-004-00": "Generic Diffusion SDE (dx = f dt + g dB)",
    "94950f49ce58b03b-008-01": "Generic Diffusion SDE (dx = f dt + g dB)",
    "0ed335b1e24597a7-004-01": "Langevin Equation (Special Case of Diffusion SDE)",
    "94950f49ce58b03b-005-00": "Langevin Equation (Special Case of Diffusion SDE)",
    "94950f49ce58b03b-027-02": "Score-Based Model: Direct Sampling Advantage",
    "0ed335b1e24597a7-004-02": "Score-Based Diffusion Model Definition",
    "0ed335b1e24597a7-004-03": "Reverse Diffusion Process Definition",
    "0ed335b1e24597a7-008-02": "Reverse Diffusion Process Definition",
    "0ed335b1e24597a7-011-00": "Reverse Diffusion Process Definition",
    "0ed335b1e24597a7-011-02": "Score-Based Diffusion Model Definition",
    "0ed335b1e24597a7-017-03": "Score-Based Diffusion Model Definition",
    "94950f49ce58b03b-014-00": "Score Function Modeling: Computational Advantages",
    "94950f49ce58b03b-014-02": "Score Function Modeling: Computational Advantages",
    "94950f49ce58b03b-020-01": "Score Function Modeling: Computational Advantages",
    "9c518e8473efc691-003-00": "Reverse Diffusion: Gaussian Conditional Parametrization",
    "9c518e8473efc691-005-04": "DPM vs DDPM Terminology Distinction",
    "9c518e8473efc691-006-03": "DPM vs DDPM Terminology Distinction",
    "9c518e8473efc691-019-01": "Direct Denoiser: Connection to Reverse Diffusion Step",
    "0ed335b1e24597a7-005-00": "Forward SDE Discretization (Euler-Maruyama)",
    "0ed335b1e24597a7-005-01": "Forward SDE Discretization (Euler-Maruyama)",
    "0ed335b1e24597a7-006-01": "Forward Diffusion as Markov Chain",
    "0ed335b1e24597a7-030-00": "Denoising Pipeline for Decoding",
    "4012dc25a0876e18-008-00": "Improved DDPM Training Strategy",
    "4012dc25a0876e18-011-03": "Imagen: Transformer Language Model Integration",
    "94950f49ce58b03b-007-01": "Brownian Motion: Gaussian Increment Property",
    "94950f49ce58b03b-018-00": "Score Function Definition (Gradient of Log-Density)",
    "9c518e8473efc691-008-00": "DPM Loss: Scale Invariance",
    "9c518e8473efc691-029-02": "Mini-Batch Sampling Strategy",
    "b4300562e2a41844-007-01": "Probabilistic Diffusion Framework",
    "b4300562e2a41844-022-00": "Optimal Latent Posterior Definition",
}


def main() -> None:
    with (ROOT / "gold_sample_working.csv").open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    missing = [r["concept_id"] for r in rows if r["concept_id"] not in TERMS]
    if missing:
        raise SystemExit(f"missing term assignment for: {missing}")

    out_path = ROOT / "gold_labels.csv"
    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["concept_id", "chapter", "term", "title", "predicted_entity_id"])
        writer.writeheader()
        for r in rows:
            writer.writerow({
                "concept_id": r["concept_id"],
                "chapter": r["chapter"],
                "term": TERMS[r["concept_id"]],
                "title": r["title"],
                "predicted_entity_id": r["predicted_entity_id"],
            })

    print(f"wrote {len(rows)} gold-labeled rows to {out_path}")


if __name__ == "__main__":
    main()
