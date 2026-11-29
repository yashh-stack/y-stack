# /ml
Label every component research-grade vs production-ready. Include baseline comparison, key metrics, and SHAP/feature importance if tree-based. Flag leakage risks (split order, target leakage, fit-on-full-data).

# /eval
Select metrics by system domain:
- **RAG**: Faithfulness, Answer Relevancy, Context Recall/Precision, p95 Latency.
- **Classifier**: Per-class Precision/Recall/Macro F1, confusion matrix, calibration curve.
- **Multi-Agent / Middleware**: Task completion rate, tool-call schema accuracy, hallucination rate, loop interception latency (<0.35 ms), state-corruption checks.
Output: Metric definitions, test-case schema (Pydantic), pass thresholds, CI regression gate.
Frameworks: Handshake AI custom eval harness, RAGAS, or DeepEval.
