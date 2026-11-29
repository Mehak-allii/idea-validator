Title:     Official APIs only, behind one Tool Layer that holds the keys
Status:    Accepted
Context:   Scouts need data from 3+ public sources. The project forbids scraping where an API exists, requires
           robots.txt, rate limits, caching and an injection sanitiser, and only M5 may reach the internet.
Options:   (1) each scout calls the internet directly, (2) scrape HTML pages, (3) all calls go through M5 using
           official APIs (HN Algolia, GitHub REST, Product Hunt GraphQL)
Decision:  (3). M5 enforces https, a domain allow-list, per-domain rate limits, retries with back-off, a TTL cache
           and the sanitiser; it adds API tokens itself so scouts never see secrets. robots.txt is checked for
           non-API hosts; official API hosts are used under their API terms (api.github.com's robots.txt targets crawlers).
Why:       One place to audit outbound traffic; the NetworkPolicy can allow egress to a single pod; keys never leave M5.
Cost:      One extra hop per request; M5 is a single point of failure for scouting (scouts fail per source, not globally).
AI use:    Drafted by AI; the allow-list, limits and source choice were reviewed and decided by us.
