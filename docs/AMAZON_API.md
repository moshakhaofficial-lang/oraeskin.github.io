# Amazon Creators API: how it runs without anyone touching it

**What it does:** twice a day (02:15 and 14:15 UTC) the deploy workflow runs `scripts/refresh-amazon-images.mjs`.
It asks the Amazon Creators API for the main image link of every product, writes `src/data/amazon-live.json`,
then builds and deploys the site. Product pages hotlink those images from Amazon's own servers.

**What it does not do:** it never downloads or hosts Amazon images, and it never shows API prices. Amazon's rules
allow price data to be cached for 1 hour only, which a static site cannot meet. Prices stay as the monthly
hand-checked figures with their "checked in <month>" note.

## One-time setup (already done if the secrets exist)
In a terminal inside this repo (you type the values yourself at the hidden prompts):

```bash
gh secret set AMAZON_CREDENTIAL_ID
gh secret set AMAZON_CREDENTIAL_SECRET
```

`AMAZON_API_VERSION` is optional and defaults to 3.2, the version India is listed under.
To run a deploy now: GitHub, Actions, Deploy to GitHub Pages, Run workflow.

## If something stops working
The refresh step never fails the deploy. If it cannot get images, the site simply shows its own drawn product cards.
Open the latest run and read the "Refresh Amazon image links" step. It prints one line saying why:

| Message | Meaning | Fix |
| --- | --- | --- |
| credentials are not set | secrets missing | run the two `gh secret set` commands |
| Amazon refused access (HTTP 403 or 401) | API access lapsed (Amazon wants referred sales that shipped in the last 30 days) or keys are wrong | keep earning referred sales, or contact Associates support; if keys were rotated, set the secrets again |
| too many failed requests | Amazon throttling or outage | usually clears by the next run |
| no images returned | access works but nothing came back | check `scripts/amazon-api-check.mjs` output |

Links older than 36 hours are ignored automatically, so stale image links never stay on the site.

## Check access by hand
```bash
read -s AMAZON_CREDENTIAL_ID; read -s AMAZON_CREDENTIAL_SECRET; export AMAZON_CREDENTIAL_ID AMAZON_CREDENTIAL_SECRET
SHOW_RAW=1 node scripts/amazon-api-check.mjs
```
