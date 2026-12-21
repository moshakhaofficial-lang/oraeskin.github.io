// Refreshes product image links from the Amazon Creators API (amazon.in) and writes src/data/amazon-live.json.
// Runs inside the GitHub Actions build (see .github/workflows/deploy.yml), twice a day, with no manual steps.
//
// Why this is built the way it is (Associates Operating Agreement, India, section 11(3) item 13):
//  - Images may NOT be downloaded or hosted. We only keep the image LINK, for at most 24 hours, and the pages hotlink it.
//  - The link is re-fetched on every build; src/data/products.ts ignores the file once it is older than 36 hours.
//  - Prices are NOT fetched or shown: the API allows caching them for only 1 hour, which a static site cannot meet.
//
// Safe by design: if the secrets are missing, the API refuses, or anything fails, the script exits 0 and leaves the
// file empty, so the site simply builds with its own drawn product cards. It never fails the deploy.
//
// Secrets (GitHub repo secrets, set once by the owner): AMAZON_CREDENTIAL_ID, AMAZON_CREDENTIAL_SECRET.
// Optional: AMAZON_API_VERSION (default 3.2, which is the version India is listed under).
import { readFileSync, writeFileSync } from 'node:fs';

const OUT = 'src/data/amazon-live.json';
const PARTNER_TAG = 'oraeskin-21';
const TOKEN_URL = {
    '3.1': 'https://api.amazon.com/auth/o2/token',
    '3.2': 'https://api.amazon.co.uk/auth/o2/token',
    '3.3': 'https://api.amazon.co.jp/auth/o2/token',
};
const { AMAZON_CREDENTIAL_ID: id, AMAZON_CREDENTIAL_SECRET: secret } = process.env;
const version = process.env.AMAZON_API_VERSION || '3.2';

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const writeResult = (items) => {
    writeFileSync(OUT, JSON.stringify({ updatedAt: Object.keys(items).length ? new Date().toISOString() : null, items }, null, 2) + '\n');
};
const giveUp = (why) => {
    console.log(`Amazon image refresh skipped: ${why}. The site will use its own product cards.`);
    writeResult({});
    process.exit(0);
};

if (!id || !secret) giveUp('credentials are not set');
if (!TOKEN_URL[version]) giveUp(`unknown AMAZON_API_VERSION "${version}"`);

const source = readFileSync('src/data/products.ts', 'utf8');
const asins = [...new Set([...source.matchAll(/"asin":\s*"([A-Z0-9]{10})"/g)].map((m) => m[1]))];
if (!asins.length) giveUp('no ASINs found');

let token;
try {
    const res = await fetch(TOKEN_URL[version], {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ grant_type: 'client_credentials', client_id: id, client_secret: secret, scope: 'creatorsapi::default' }),
    });
    const body = await res.json().catch(() => ({}));
    if (!res.ok || !body.access_token) giveUp(`token request failed (HTTP ${res.status})`);
    token = body.access_token;
} catch (e) {
    giveUp(`token request error (${e.message})`);
}

async function getItems(batch) {
    for (let attempt = 0; attempt < 4; attempt++) {
        const res = await fetch('https://creatorsapi.amazon/catalog/v1/getItems', {
            method: 'POST',
            headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json', 'x-marketplace': 'www.amazon.in' },
            body: JSON.stringify({
                itemIds: batch,
                itemIdType: 'ASIN',
                marketplace: 'www.amazon.in',
                partnerTag: PARTNER_TAG,
                resources: ['images.primary.large'],
            }),
        });
        if (res.status === 429) { await sleep(3000 * 2 ** attempt); continue; } // throttled: back off and retry
        return { status: res.status, data: await res.json().catch(() => ({})) };
    }
    return { status: 429, data: {} };
}

const items = {};
let failedBatches = 0;
for (let i = 0; i < asins.length; i += 10) {
    const { status, data } = await getItems(asins.slice(i, i + 10));
    if (status === 403 || status === 401) giveUp(`Amazon refused access (HTTP ${status}); API access may have lapsed`);
    if (status !== 200) { failedBatches++; if (failedBatches >= 3) giveUp(`too many failed requests (last HTTP ${status})`); }
    for (const it of data.itemsResult?.items ?? []) {
        const url = it.images?.primary?.large?.url;
        if (it.asin && typeof url === 'string' && url.startsWith('https://m.media-amazon.com/')) items[it.asin] = url;
    }
    await sleep(1200); // stay under the starting limit of 1 request per second
}

if (!Object.keys(items).length) giveUp('no images returned');
writeResult(items);
console.log(`Amazon image refresh OK: ${Object.keys(items).length} of ${asins.length} products have a live image link.`);
