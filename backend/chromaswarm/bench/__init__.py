"""Model benchmark: which model writes the most faithful clone of a reference page (docs/08_MODEL_BENCHMARK.md).

Every model gets the same brief (screenshot tiles + the reference's DESIGN.md, read once by the rule-based
Clone reader) and writes one Next.js page; every page is scored by the same existing measurements
(clone/conformance.py, clone/fidelity.py, clone/sketch.compare_pixels, qa/master.py). No model grades.

    uv run python -m chromaswarm.bench --sites linear,kyoto-demo,paulgraham --runs 2
"""
