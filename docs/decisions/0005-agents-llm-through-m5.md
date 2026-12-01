Title:     Agents call the hosted LLM through M5, with a deterministic fallback; only relevant evidence counts
Status:    Accepted
Context:   Validators (M9), idea agents (M8) and the critic (M12) need a hosted model, but only M5 may reach the internet.
           The knowledge base always returns some results, so "3 sources" could be met by unrelated cards.
Options:   (1) each agent calls the model API directly, (2) all model calls go through M5 /fetch, (3) no hosted model
Decision:  (2). M5 adds the key, rate-limits and caches identical requests (cheaper; replays are deterministic).
           With LLM_PROVIDER=fake (or no key) agents use rule-based scores from computed features, so tests and demos run offline.
           For the evidence gate, a card counts only if it shares 2+ key words with the idea, or 1 key word and was in
           the top 3 results of a query (EVIDENCE_MIN_OVERLAP).
Why:       One egress point and one secret; failures are visible (agents abstain with the error) instead of silent.
           Absurd ideas now get INSUFFICIENT EVIDENCE instead of a fake GO.
Cost:      Extra hop per model call; the relevance rule is lexical and can miss pure synonyms (the reranker still orders results).
AI use:    Drafted by AI; the end-to-end test (GO / PIVOT / INSUFFICIENT on three ideas) was run and checked by us.
