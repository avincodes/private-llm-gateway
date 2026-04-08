"""Toy fully-homomorphic-encryption sentiment demo.

This module exists to illustrate the *shape* of an FHE-enabled
inference pipeline, not to be a production anything. The main gateway
does not use FHE: it uses plaintext substitution, which is the only
approach on the comparison table in the README that works with
frontier models today. FHE is where this area is eventually going,
and this file shows you what the caller code looks like when it gets
there.

The demo trains a logistic-regression sentiment classifier on a
hardcoded 20-example corpus, then runs inference in two modes:

1. **Plaintext** (always available) — so you can run this file with
   nothing but the Python standard library.
2. **FHE via ``concrete-ml``** (optional) — if ``concrete-ml`` is
   importable, we compile the classifier to an FHE circuit, encrypt
   the input, run inference on ciphertext, and decrypt the output.
   Otherwise we print the command you would run to enable it.

Usage:

    python -m fhe_demo.sentiment "this product is amazing"
    python -m fhe_demo.sentiment --train-report
"""

from __future__ import annotations

import math
import re
import sys
from dataclasses import dataclass
from typing import List, Tuple

# ---------------------------------------------------------------------------
# Tiny toy dataset
# ---------------------------------------------------------------------------

CORPUS: List[Tuple[str, int]] = [
    ("this product is amazing and i love it", 1),
    ("absolutely fantastic experience", 1),
    ("great quality and fast shipping", 1),
    ("i am very happy with this purchase", 1),
    ("works exactly as described wonderful", 1),
    ("excellent build and beautiful design", 1),
    ("highly recommend to everyone", 1),
    ("perfect for my needs very pleased", 1),
    ("five stars great value", 1),
    ("delighted with the result", 1),
    ("terrible waste of money", 0),
    ("broke after one day awful", 0),
    ("the worst purchase i ever made", 0),
    ("do not buy this garbage", 0),
    ("cheap feeling and poorly made", 0),
    ("arrived damaged and useless", 0),
    ("completely disappointed and angry", 0),
    ("horrible quality would not recommend", 0),
    ("bad experience bad product", 0),
    ("regret buying this item", 0),
]

VOCAB = sorted({tok for text, _ in CORPUS for tok in re.findall(r"[a-z]+", text)})
VOCAB_INDEX = {w: i for i, w in enumerate(VOCAB)}


def vectorise(text: str) -> List[int]:
    vec = [0] * len(VOCAB)
    for tok in re.findall(r"[a-z]+", text.lower()):
        idx = VOCAB_INDEX.get(tok)
        if idx is not None:
            vec[idx] += 1
    return vec


# ---------------------------------------------------------------------------
# Logistic regression trained with plain gradient descent
# ---------------------------------------------------------------------------


@dataclass
class LogReg:
    weights: List[float]
    bias: float

    def predict_proba(self, x: List[int]) -> float:
        z = self.bias + sum(w * xi for w, xi in zip(self.weights, x))
        return 1.0 / (1.0 + math.exp(-z))

    def predict(self, x: List[int]) -> int:
        return 1 if self.predict_proba(x) >= 0.5 else 0


def train(epochs: int = 400, lr: float = 0.1) -> LogReg:
    n_features = len(VOCAB)
    weights = [0.0] * n_features
    bias = 0.0
    xs = [vectorise(text) for text, _ in CORPUS]
    ys = [label for _, label in CORPUS]

    for _ in range(epochs):
        for x, y in zip(xs, ys):
            z = bias + sum(w * xi for w, xi in zip(weights, x))
            p = 1.0 / (1.0 + math.exp(-z))
            err = p - y
            bias -= lr * err
            for i, xi in enumerate(x):
                if xi:
                    weights[i] -= lr * err * xi
    return LogReg(weights=weights, bias=bias)


# ---------------------------------------------------------------------------
# FHE path (optional)
# ---------------------------------------------------------------------------


def run_fhe(model: LogReg, text: str) -> str:
    """Run inference under FHE if ``concrete-ml`` is available.

    We use the concrete-ml ``LogisticRegression`` wrapper, which compiles
    a sklearn-like model to an FHE circuit. Because the main point of
    this file is *shape*, not accuracy, we refit on the toy corpus
    inside this function so the demo is hermetic.
    """
    try:
        import numpy as np  # type: ignore
        from concrete.ml.sklearn import LogisticRegression  # type: ignore
    except Exception:
        return (
            "(concrete-ml not installed — install with "
            "`pip install concrete-ml` to run the actual FHE path)"
        )

    xs = np.array([vectorise(t) for t, _ in CORPUS])
    ys = np.array([label for _, label in CORPUS])

    clf = LogisticRegression(n_bits=6)
    clf.fit(xs, ys)
    clf.compile(xs)

    x = np.array([vectorise(text)])
    # execute = True runs the encrypted circuit end to end.
    pred = clf.predict(x, fhe="execute")
    return f"fhe_prediction={int(pred[0])}"


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def main(argv: List[str] | None = None) -> int:
    argv = list(argv if argv is not None else sys.argv[1:])

    show_report = False
    if "--train-report" in argv:
        show_report = True
        argv.remove("--train-report")

    text = " ".join(argv) or "this product is amazing and i love it"
    model = train()

    x = vectorise(text)
    p = model.predict_proba(x)
    label = "positive" if p >= 0.5 else "negative"
    print(f"input:           {text!r}")
    print(f"plaintext:       p(positive)={p:.3f}  label={label}")
    print(f"fhe:             {run_fhe(model, text)}")

    if show_report:
        correct = sum(
            1 for text_, y_ in CORPUS
            if model.predict(vectorise(text_)) == y_
        )
        print(f"train accuracy:  {correct}/{len(CORPUS)}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
