# Automatic articles (no Claude needed)

**What it does:** every 2 to 3 days (the job runs daily at 10:30 IST and waits 2 days between guides) the "Auto Articles" workflow publishes one buying guide.
1. It takes the next `pending` topic from `src/data/article-queue.json`.
2. It searches Amazon.in through the Creators API and keeps 3 to 4 **in-stock** products that have a price and a feature list.
3. Google Gemini writes the guide using **only those facts**.
4. The guide must pass hard checks AND a second AI fact-check. If it fails after 3 tries nothing is published.
   After 2 failed runs the topic is marked `skipped` so the queue keeps moving.
5. It adds a hero card, updates the sitemap, commits, and starts the normal deploy.

**Checks that block publishing:** any rating, star, review, bestseller or "we tested" wording; any price that is not
one of the API prices; any link other than the exact tagged Amazon.in product links; missing table or FAQ; wrong length;
and any claim the second AI pass cannot find in the product facts.

**What it cannot check:** whether an AI fact-check missed something subtle. Articles go live without a human look,
so skim the site now and then. To remove one, delete its file in `src/pages/blog/` and push.

## One-time setup
Get a free key at Google AI Studio, then in a terminal inside this repo (you type the value at the hidden prompt):

```bash
gh secret set GEMINI_API_KEY
```

The Amazon secrets are already set (`AMAZON_CREDENTIAL_ID`, `AMAZON_CREDENTIAL_SECRET`).
Optional: pin a model with a repo variable named `GEMINI_MODEL` (default `gemini-3.6-flash`).

## Test first (dry run, publishes nothing)
GitHub, Actions, Auto Articles, Run workflow (leave "Dry run" ticked). Read the log: it prints the products found and the
whole article that would be published, or the exact reason it was rejected.

## Day to day
- **More topics:** add entries to `src/data/article-queue.json` (slug must be new; `searchKeywords` is what is searched on Amazon.in).
- **Pause:** Actions, Auto Articles, "..." menu, Disable workflow.
- **Change speed:** edit the `cron` line in `.github/workflows/auto_articles.yml`.
- **Google free tier note:** Google may use free-tier prompts to improve its products. The prompts only contain public Amazon listing text.
- Like the image refresh, this stops working if Amazon turns off API access (30 days with no shipped referred sales).
