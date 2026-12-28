// Writes and publishes ONE buying guide, with no human or Claude involved. Run by .github/workflows/auto_articles.yml.
//
// How it stays honest (the whole point of this design):
//  1. Products come from the Amazon Creators API (SearchItems) and must be in stock with a buy-box price.
//  2. The AI writer (Google Gemini) is given ONLY those API facts and told to use nothing else about the products.
//  3. The article must pass hard checks (banned phrases, price figures, links, structure) AND a second AI pass that
//     compares every product claim with the facts. If anything fails, nothing is published and the topic stays queued.
//  4. Frontmatter, links, dates, the price note and the disclosure come from this script, not from the AI.
//
// Secrets: AMAZON_CREDENTIAL_ID, AMAZON_CREDENTIAL_SECRET, GEMINI_API_KEY. Optional: AMAZON_API_VERSION (3.2),
// GEMINI_MODEL (default gemini-3.6-flash), TOPIC (a slug from the queue), DRY_RUN=1 (print, write nothing).
// Usage: node scripts/auto-article.mjs            (normal)      node scripts/auto-article.mjs --selftest
import { readFileSync, writeFileSync, existsSync, readdirSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { approxPrice } from '../src/data/products.ts';

const QUEUE = 'src/data/article-queue.json';
const BLOG = 'src/pages/blog';
const TAG = 'oraeskin-21';
const MODEL = process.env.GEMINI_MODEL || 'gemini-3.6-flash';
const DRY = process.env.DRY_RUN === '1' || process.env.DRY_RUN === 'true';
const TOKEN_URL = { '3.1': 'https://api.amazon.com/auth/o2/token', '3.2': 'https://api.amazon.co.uk/auth/o2/token', '3.3': 'https://api.amazon.co.jp/auth/o2/token' };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const log = (...a) => console.log(...a);
const stop = (why) => { log(`NOT PUBLISHED: ${why}`); process.exit(0); };

// ───────────────────────────── checks (also used by --selftest) ─────────────────────────────
const BANNED = [
    [/\b(ratings?|rated|stars?|star-rated|reviewers?|reviewed by|customer reviews?)\b/i, 'rating/review wording (Associates rule: no Amazon ratings)'],
    [/\b\d(\.\d)?\s*(\/|out of)\s*5\b/i, 'a score out of 5'],
    [/\b(best-?sell(er|ing)|top[- ]?sell(er|ing)|#\s?1|number one|no\. ?1)\b/i, 'bestseller claim'],
    [/\b(we|our team|i)\s+(tested|tried|used|tested out|reviewed|ran|measured|compared in|found that)\b/i, 'claims OraeSkin tested the product'],
    [/\b(hands-on|lab[- ]tested|in our (testing|experience|tests))\b/i, 'invented testing claim'],
    [/\b(clinically (proven|tested)|dermatologist[- ]recommended|doctor[- ]approved|guaranteed|miracle|cures?|permanent(ly)?)\b/i, 'unsupported medical/absolute claim'],
    [/\b(price drop|price alert|lowest price|all[- ]time low|limited[- ]time|hurry|deal ends|flash sale|coupon)\b/i, 'price tracking / urgency wording'],
    [/<\/?[a-z][^>]*>/i, 'raw HTML'],
    [/\b(all (three|four|five|these|of these|of them)|every (one|product|model)|each of the (products|listings))\b/i, 'over-broad claim across products (say which products, not "all")'],
];
const normMoney = (s) => String(s).replace(/[₹,\s]/g, '').replace(/\.0+$/, '').replace(/(\.\d)0$/, '$1');

export function validate(body, facts, { minWords = 850, maxWords = 2200 } = {}) {
    const errs = [];
    const words = body.split(/\s+/).filter(Boolean).length;
    if (words < minWords || words > maxWords) errs.push(`word count ${words} outside ${minWords}-${maxWords}`);
    for (const [re, why] of BANNED) { const m = body.match(re); if (m) errs.push(`banned: ${why} ("${m[0]}")`); }

    const allowedMoney = new Set();
    for (const f of facts) for (const v of [f.price, f.mrp]) if (v != null) allowedMoney.add(normMoney(v));
    for (const m of body.matchAll(/₹\s?([\d,]+(?:\.\d+)?)/g)) {
        if (!allowedMoney.has(normMoney(m[1]))) errs.push(`price figure ₹${m[1]} is not in the API facts`);
    }

    const allowedUrls = new Set(facts.map((f) => f.url));
    for (const m of body.matchAll(/\]\(([^)\s]+)\)/g)) {
        const u = m[1];
        if (u.startsWith('/')) { if (!internalExists(u)) errs.push(`internal link does not exist: ${u}`); }
        else if (!allowedUrls.has(u)) errs.push(`link not allowed: ${u}`);
    }
    if (/https?:\/\/(?!www\.amazon\.in\/dp\/)/i.test(body)) errs.push('contains a URL that is not an Amazon.in product link');
    for (const f of facts) {
        if (!body.includes(f.url)) errs.push(`missing the Amazon link for ${f.asin}`);
        if (!new RegExp(escapeRe(f.brand), 'i').test(body)) errs.push(`brand "${f.brand}" never mentioned`);
    }
    if ((body.match(/^## /gm) || []).length < 5) errs.push('fewer than 5 sections');
    if ((body.match(/^### /gm) || []).length < 4) errs.push('fewer than 4 FAQ/sub headings');
    if (!/^\|.*\|\s*$/m.test(body)) errs.push('no comparison table');
    if (!body.includes('{{PRICE_NOTE}}')) errs.push('missing {{PRICE_NOTE}} marker');
    if (!/frequently asked questions/i.test(body)) errs.push('no FAQ section');
    return errs;
}
const escapeRe = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
function internalExists(u) {
    const p = u.split('#')[0].replace(/\/$/, '');
    if (p.startsWith('/blog/')) return existsSync(`${BLOG}/${p.slice(6)}.md`);
    if (p.startsWith('/reviews/')) return new RegExp(`"id":\\s*"${escapeRe(p.slice(9))}"`).test(readFileSync('src/data/products.ts', 'utf8'));
    return false;
}

// ───────────────────────────── selftest ─────────────────────────────
if (process.argv.includes('--selftest')) {
    const facts = [{ asin: 'B000000001', brand: 'Acme', price: '₹399.00', mrp: '₹499.00', url: `https://www.amazon.in/dp/B000000001?tag=${TAG}` }];
    const filler = Array.from({ length: 900 }, () => 'word').join(' ');
    const good = `## A\n${filler}\n## B\n## C\n## D\n## Frequently Asked Questions\n### q1\n### q2\n### q3\n### q4\n| a | b |\n| - | - |\nAcme costs ₹399 (M.R.P. ₹499). [Check](${facts[0].url})\n{{PRICE_NOTE}}`;
    const cases = [
        ['good article passes', good, 0],
        ['rating word fails', good + ' It has great ratings.', 1],
        ['invented price fails', good + ' Only ₹299 today.', 1],
        ['we tested fails', good + ' We tested this for a week.', 1],
        ['foreign link fails', good + ' [x](https://example.com/a)', 2],
        ['best seller fails', good + ' The best-selling pick.', 1],
        ['all four claim fails', good + ' All four have a swivel cord.', 1],
        ['too short fails', '## a\n' + 'word '.repeat(10), 1],
    ];
    let bad = 0;
    for (const [name, text, minErrs] of cases) {
        const e = validate(text, facts);
        const ok = minErrs === 0 ? e.length === 0 : e.length >= 1;
        if (!ok) bad++;
        log(`${ok ? 'PASS' : 'FAIL'}  ${name}${e.length ? '  -> ' + e[0] : ''}`);
    }
    process.exit(bad ? 1 : 0);
}

// ───────────────────────────── Amazon (Creators API) ─────────────────────────────
const { AMAZON_CREDENTIAL_ID: cid, AMAZON_CREDENTIAL_SECRET: csec, GEMINI_API_KEY: gkey } = process.env;
const version = process.env.AMAZON_API_VERSION || '3.2';
if (!cid || !csec) stop('Amazon credentials are not set');
if (!gkey) stop('GEMINI_API_KEY is not set');
if (!TOKEN_URL[version]) stop(`unknown AMAZON_API_VERSION ${version}`);

const queue = JSON.parse(readFileSync(QUEUE, 'utf8'));
const existingSlugs = new Set(readdirSync(BLOG).map((f) => f.replace(/\.md$/, '')));
const wanted = process.env.TOPIC;
if (!wanted && !DRY) {
    const last = queue.topics.filter((t) => t.status === 'published' && t.date).map((t) => t.date).sort().pop();
    if (last && (Date.now() - Date.parse(last)) / 86400000 < 1.9) stop(`an article was already published on ${last}; waiting at least 2 days between guides`);
}
const topic = queue.topics.find((t) => (wanted ? t.slug === wanted : t.status === 'pending' && !existingSlugs.has(t.slug)));
if (!topic) stop(wanted ? `topic ${wanted} not found` : 'no pending topics left in the queue');
if (existingSlugs.has(topic.slug) && !DRY) stop(`${topic.slug} already exists`);
log(`Topic: ${topic.title} (search: "${topic.searchKeywords}")`);

const tokRes = await fetch(TOKEN_URL[version], { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ grant_type: 'client_credentials', client_id: cid, client_secret: csec, scope: 'creatorsapi::default' }) });
const tok = await tokRes.json().catch(() => ({}));
if (!tokRes.ok || !tok.access_token) stop(`Amazon token failed (HTTP ${tokRes.status})`);

async function amazon(path, body) {
    for (let i = 0; i < 4; i++) {
        const r = await fetch(`https://creatorsapi.amazon/catalog/v1/${path}`, { signal: AbortSignal.timeout(60000), method: 'POST', headers: { Authorization: `Bearer ${tok.access_token}`, 'Content-Type': 'application/json', 'x-marketplace': 'www.amazon.in' }, body: JSON.stringify(body) });
        if (r.status === 429) { await sleep(3000 * 2 ** i); continue; }
        return { status: r.status, data: await r.json().catch(() => ({})) };
    }
    return { status: 429, data: {} };
}
const { status, data } = await amazon('searchItems', {
    keywords: topic.searchKeywords, searchIndex: topic.searchIndex || 'Beauty', itemCount: 10, partnerTag: TAG, marketplace: 'www.amazon.in',
    resources: ['itemInfo.title', 'itemInfo.byLineInfo', 'itemInfo.features', 'offersV2.listings.price', 'offersV2.listings.availability', 'offersV2.listings.isBuyBoxWinner'],
});
if (status !== 200) stop(`Amazon SearchItems failed (HTTP ${status}): ${JSON.stringify(data).slice(0, 300)}`);

const NOISE = /\b(combo|pack of \d|set of \d|refill|sample|travel kit|\d\s?in\s?1 kit|gift (set|hamper|box))\b/i;
const seenBrand = {};
const facts = [];
for (const it of data.searchResult?.items ?? []) {
    const listing = it.offersV2?.listings?.find((l) => l.isBuyBoxWinner) ?? it.offersV2?.listings?.[0];
    const title = it.itemInfo?.title?.displayValue;
    const brand = it.itemInfo?.byLineInfo?.brand?.displayValue;
    const price = listing?.price?.money?.displayAmount;
    const features = it.itemInfo?.features?.displayValues ?? [];
    if (!title || !brand || !price || !features.length || listing?.availability?.type?.startsWith('OUT') || /unavailable/i.test(listing?.availability?.message || '')) continue;
    if (/^(generic|unbranded|unknown|na|n\/a)$/i.test(brand.trim())) continue;
    if (NOISE.test(title) || (seenBrand[brand] = (seenBrand[brand] || 0) + 1) > 2) continue;
    facts.push({
        asin: it.asin, title, brand: brand.split(":")[0].trim(), price, mrp: listing?.price?.savingBasis?.money?.displayAmount ?? null,
        stock: listing?.availability?.message || 'In stock', features: features.slice(0, 8).map((f) => f.slice(0, 600)),
        url: `https://www.amazon.in/dp/${it.asin}?tag=${TAG}`,
    });
    if (facts.length === 4) break;
}
if (facts.length < 3) stop(`only ${facts.length} usable in-stock products found for "${topic.searchKeywords}" (need 3)`);
log(`Products: ${facts.map((f) => `${f.brand} ${f.price}`).join(' | ')}`);

// ───────────────────────────── Gemini ─────────────────────────────
const MODELS = [...new Set([MODEL, 'gemini-3.6-flash', 'gemini-3.8-flash', 'gemini-3.5-flash-lite', 'gemini-3.1-flash-lite'])];
let workingModel = null;
async function gemini(system, user) {
    const order = workingModel ? [workingModel] : MODELS;
    let last = '';
    for (let round = 0; round < 5; round++) {
        for (const model of order) {
            let r;
            try {
                r = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent`, {
                    method: 'POST', headers: { 'x-goog-api-key': gkey, 'Content-Type': 'application/json' },
                    body: JSON.stringify({ systemInstruction: { parts: [{ text: system }] }, contents: [{ role: 'user', parts: [{ text: user }] }], generationConfig: { maxOutputTokens: 8192 } }),
                    signal: AbortSignal.timeout(120000), // a hung request must not hang or crash the whole run
                });
            } catch (e) {
                last = `${model}: no answer (${e.name === 'TimeoutError' ? 'timed out after 120s' : e.message})`;
                log(`Gemini problem -> ${last}`);
                continue;
            }
            const j = await r.json().catch(() => ({}));
            if (r.ok) {
                const text = (j.candidates?.[0]?.content?.parts ?? []).map((p) => p.text || '').join('').trim();
                if (text) { workingModel = model; return text; }
                last = `${model}: empty reply (${j.candidates?.[0]?.finishReason || j.promptFeedback?.blockReason || 'unknown reason'})`;
            } else {
                last = `${model}: HTTP ${r.status} ${(j.error?.message || JSON.stringify(j)).slice(0, 220)}`;
            }
            log(`Gemini problem -> ${last}`);
            if (r.status === 400 || r.status === 401 || r.status === 403) continue; // bad request or key: try the next model
        }
        await sleep(10000 * 2 ** round);
    }
    stop(`Gemini failed on every model. Last: ${last}`);
}

const SYSTEM = `You write buying guides for OraeSkin, an independent Indian skincare and hair-styling-tools site. Readers are in India.
ABSOLUTE RULES:
- For each product use ONLY the facts given in the PRODUCT FACTS block. Do not add ingredients, sizes, specs, certifications, results or prices that are not there. If a fact is not given, do not mention it.
- Attribute product claims to the listing ("the listing says", "per the listing"). Treat brand marketing as the brand's claim, not as proven.
- Never say or imply OraeSkin tested, tried or used any product. Never mention ratings, stars, reviews, reviewers, bestsellers or popularity.
- Use only the exact prices given, written like ₹399. Never mention M.R.P. or discounts. Do not compute other money amounts.
- Do not make medical claims. For acne or skin conditions say a dermatologist should be seen for persistent problems.
- Plain, honest, practical tone. Say who each product suits and who should skip it. Mention real limits (for example: a listing does not mention a feature).
- General how-to advice (how to use, mistakes to avoid, FAQ answers about technique) is allowed if conservative and widely accepted, but present it as general advice ("as a general rule"). NEVER attribute general advice to the listings, and never write that "the listings state/specify/say" something unless the PRODUCT FACTS for the product(s) you name actually say it.
- Do not generalise across products (no "all four", "every model", "explicitly"). Name the specific products a fact applies to.
- Proofread: no typos or garbled words.
OUTPUT FORMAT, exactly:
DESCRIPTION: <one sentence under 150 characters>
KEYWORDS: <8 comma-separated search phrases>
TOPPICK: <number of the product that best suits most readers>
---BODY---
<markdown article body, no title line, no frontmatter>
BODY STRUCTURE (in this order, using ## headings):
1. An opening of 2 short paragraphs with the honest short answer (no heading).
2. "## Quick Comparison": a markdown table with one ROW per product and these columns: Product, Price, Key features (under 12 words), Best for, Amazon link. The Amazon link cell is [Check price on Amazon.in](URL) using the exact URL given. Right after the table put a line containing only {{PRICE_NOTE}}
3. One "## " section per product with 2 short paragraphs (what the listing says; who it suits and who should skip it) ending with: 👉 **[Check the <short name> price on Amazon.in](URL)** using the exact URL given.
4. "## Which Should You Buy?" as a bullet list.
5. "## How to Choose and Use" with practical guidance (numbered steps).
6. "## Mistakes to Avoid" numbered list of 4 to 6.
7. "## Frequently Asked Questions" with 5 questions as "### " headings and short answers.
Links: only the exact Amazon URLs provided, plus no other links. Length 1000 to 1600 words.`;

const factsBlock = facts.map((f, i) => `PRODUCT ${i + 1}\nName on Amazon: ${f.title}\nBrand: ${f.brand}\nPrice: ${f.price}\nStock: ${f.stock}\nURL: ${f.url}\nListing features:\n${f.features.map((x) => `- ${x}`).join('\n')}`).join('\n\n');

let article = null, feedback = '';
for (let attempt = 1; attempt <= 3 && !article; attempt++) {
    const out = await gemini(SYSTEM, `TOPIC: ${topic.title}\n\nPRODUCT FACTS\n${factsBlock}${feedback ? `\n\nYour previous draft was rejected. Fix these problems and write the whole article again:\n${feedback}` : ''}`);
    const m = out.match(/DESCRIPTION:\s*(.+)\nKEYWORDS:\s*(.+)\nTOPPICK:\s*(\d+)\s*\n---BODY---\n([\s\S]+)/);
    if (!m) { feedback = 'Output did not follow the exact OUTPUT FORMAT (DESCRIPTION, KEYWORDS, TOPPICK, ---BODY---).'; log(`attempt ${attempt}: bad format`); continue; }
    const [, description, keywords, pick, body] = m;
    const errs = validate(body, facts);
    if (errs.length) { feedback = errs.map((e) => `- ${e}`).join('\n'); log(`attempt ${attempt}: failed checks:\n${feedback}`); continue; }
    const verdict = await gemini(
        'You are a strict fact-checker. Compare the ARTICLE with the PRODUCT FACTS. List every product claim in the article (ingredient, spec, size, feature, certification, result, price) that is NOT supported by the facts, and every sentence implying the writer tested a product or citing ratings/reviews. Check especially every sentence that says what "the listing(s)" state, every sentence that generalises across products ("all", "every"), and any typo or garbled word. If there are none, answer exactly: PASS. Otherwise answer FAIL followed by one line per problem.',
        `PRODUCT FACTS\n${factsBlock}\n\nARTICLE\n${body}`);
    if (!/^PASS\b/.test(verdict)) { feedback = `A fact-check found unsupported claims:\n${verdict.slice(0, 1500)}`; log(`attempt ${attempt}: fact-check failed:\n${verdict.slice(0, 800)}`); continue; }
    article = { description: description.trim().slice(0, 158), keywords: keywords.trim(), pick: Math.min(Math.max(parseInt(pick, 10) || 1, 1), facts.length) - 1, body: body.trim() };
}
if (!article) {
    // After two failed runs the topic is skipped so one hard topic never blocks the queue.
    const fails = (queue.topics.find((x) => x.slug === topic.slug).failures || 0) + 1;
    if (!DRY) markStatus(fails >= 2 ? 'skipped' : 'pending', { failures: fails });
    stop('the article did not pass the checks after 3 attempts; nothing published');
}

// ───────────────────────────── assemble and publish ─────────────────────────────
const now = new Date();
const ist = new Date(now.getTime() + 5.5 * 3600 * 1000);
const dateISO = ist.toISOString().slice(0, 10);
const dateHuman = `${ist.getUTCDate()} ${['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'][ist.getUTCMonth()]} ${ist.getUTCFullYear()}`;
const note = `*Prices were checked on Amazon.in on ${dateHuman} and change often. The price shown on Amazon.in when you buy is the price that applies.*`;
const pick = facts[article.pick];
// The header name comes from the Amazon title, which can carry marketing claims ("India's No.1 ..."). Keep only the product
// name and fall back to a plain label if any banned wording survives.
let topPickName = pick.title.split(/\s[–—-]\s|[|,(]/)[0].trim().slice(0, 90);
if (BANNED.some(([re]) => re.test(topPickName)) || /\bno\.?\s?1\b/i.test(topPickName)) topPickName = `${pick.brand} top pick`;
const q = (s) => JSON.stringify(s);
// Published guides show the same rounded "~" prices as the rest of the site; the checks above ran on the exact ones.
const rounded = (text) => String(text).replace(/~?₹\s?([\d,]+(?:\.\d+)?)/g, (_, n) => approxPrice(Number(n.replace(/,/g, ''))));
const front = `---
layout: ../../layouts/BlogPost.astro
title: ${q(topic.title)}
image: "/images/products/guide-${topic.slug}.jpg"
date: ${q(dateISO)}
category: "Buying Guides"
keywords: ${q(article.keywords)}
description: ${q(rounded(article.description))}
topPickTitle: ${q(topPickName)}
topPickBrand: ${q(pick.brand)}
topPickAsin: ${q(pick.asin)}
topPickPrice: ${q(rounded(pick.price))}
---

`;
const STOP = new Set(['best', 'india', 'the', 'and', 'for', 'with', 'in', 'of', 'to', 'a', 'on']);
const toks = (x) => new Set(x.toLowerCase().replace(/[^a-z0-9 ]+/g, ' ').split(/\s+/).filter((w) => w.length > 2 && !STOP.has(w)));
const mine = toks(`${topic.title} ${topic.searchKeywords}`);
const related = readdirSync(BLOG).filter((f) => f.endsWith('.md') && f !== `${topic.slug}.md`).map((f) => {
    const txt = readFileSync(`${BLOG}/${f}`, 'utf8');
    const title = (txt.match(/^title:\s*"(.*)"/m) || [])[1];
    const score = title ? [...toks(f.replace(/\.md$/, '').replace(/-/g, ' ') + ' ' + title)].filter((w) => mine.has(w)).length : 0;
    return { slug: f.replace(/\.md$/, ''), title, score };
}).filter((r) => r.title && r.score >= 2).sort((a, b) => b.score - a.score).slice(0, 3);
const relatedMd = related.length ? `\n\n## Related Guides\n\n${related.map((r) => `- [${r.title}](/blog/${r.slug}/)`).join('\n')}` : '';
const finalMd = front + rounded(article.body).replace(/(?<!\\)~(?=₹)/g, '\\~').replaceAll('{{PRICE_NOTE}}', note) + relatedMd + '\n';

if (DRY) { log('\n===== DRY RUN: would publish =====\n' + finalMd); process.exit(0); }

writeFileSync(`${BLOG}/${topic.slug}.md`, finalMd);
execFileSync('python3', ['scripts/make-guide-card.py', `public/images/products/guide-${topic.slug}.jpg`, topic.title, topic.cardCategory, topic.cardSub], { stdio: 'inherit' });
markStatus('published', { slug: topic.slug, date: dateISO, asins: facts.map((f) => f.asin) });
execFileSync('node', ['scripts/update-sitemap.mjs'], { stdio: 'inherit' });
log(`PUBLISHED: /blog/${topic.slug}/`);

function markStatus(s, extra = {}) {
    const t = queue.topics.find((x) => x.slug === topic.slug);
    Object.assign(t, { status: s, ...extra });
    writeFileSync(QUEUE, JSON.stringify(queue, null, 2) + '\n');
}
