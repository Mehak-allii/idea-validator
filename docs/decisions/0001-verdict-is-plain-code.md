Title:     The verdict is decided by plain code (M11), never by a model
Status:    Accepted
Context:   LLM judges drift and are hard to test. The project requires explainable, repeatable verdicts.
Options:   (1) LLM outputs the verdict, (2) LLM scores + deterministic rules, (3) rules only, no LLM
Decision:  (2). Models give evidence-backed 0-5 scores; M11 applies gates, weights, thresholds, sensitivity.
Why:       Same input gives the same output; every gate and threshold edge is unit-tested (26 tests).
Cost:      Rules and weights are subjective, so we report stability (BORDERLINE) and tune against human labels.
AI use:    Drafted by AI; formula checked by us against the worked example in Description §5.4 (70.5 / 69.9 / 73.5).
