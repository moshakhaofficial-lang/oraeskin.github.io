// One-off check of the Amazon Creators API for amazon.in. Read-only: it fetches a few products and prints
// what comes back (title, price, availability, image URL). It saves nothing and changes nothing.
//
// Keys come from environment variables so they never appear in chat or in the repo:
//   read -s AMAZON_CREDENTIAL_ID; read -s AMAZON_CREDENTIAL_SECRET; export AMAZON_CREDENTIAL_ID AMAZON_CREDENTIAL_SECRET
//   AMAZON_API_VERSION=3.2 node scripts/amazon-api-check.mjs [ASIN ...]
//
// AMAZON_API_VERSION is the "Version" shown next to your credential (3.1 NA, 3.2 EU, 3.3 FE). India is listed under 3.2.
const TOKEN_URL = {
    '3.1': 'https://api.amazon.com/auth/o2/token',
    '3.2': 'https://api.amazon.co.uk/auth/o2/token',
    '3.3': 'https://api.amazon.co.jp/auth/o2/token',
};
const { AMAZON_CREDENTIAL_ID: id, AMAZON_CREDENTIAL_SECRET: secret, AMAZON_API_VERSION: version = '3.2' } = process.env;
if (!id || !secret) { console.error('Set AMAZON_CREDENTIAL_ID and AMAZON_CREDENTIAL_SECRET first (see the comment at the top of this file).'); process.exit(1); }
if (!TOKEN_URL[version]) { console.error(`Unknown AMAZON_API_VERSION "${version}". Use 3.1, 3.2 or 3.3.`); process.exit(1); }

const asins = process.argv.slice(2);
if (!asins.length) asins.push('B09FPS9D5T', 'B096PJMGPL', 'B01N33BLDT'); // Minimalist SPF 50, Minimalist salicylic wash, Havells HD3151

const tokenRes = await fetch(TOKEN_URL[version], {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ grant_type: 'client_credentials', client_id: id, client_secret: secret, scope: 'creatorsapi::default' }),
});
const tokenBody = await tokenRes.json().catch(() => ({}));
if (!tokenRes.ok || !tokenBody.access_token) {
    console.error(`Token request failed (HTTP ${tokenRes.status}):`, tokenBody.error || tokenBody.error_description || tokenBody);
    console.error('If this says invalid_client, check the Version next to your credential and set AMAZON_API_VERSION to match.');
    process.exit(1);
}
console.log(`Token OK (valid ${tokenBody.expires_in}s)`);

const res = await fetch('https://creatorsapi.amazon/catalog/v1/getItems', {
    method: 'POST',
    headers: { Authorization: `Bearer ${tokenBody.access_token}`, 'Content-Type': 'application/json', 'x-marketplace': 'www.amazon.in' },
    body: JSON.stringify({
        itemIds: asins,
        itemIdType: 'ASIN',
        marketplace: 'www.amazon.in',
        partnerTag: 'oraeskin-21',
        resources: ['images.primary.large', 'itemInfo.title', 'itemInfo.byLineInfo', 'offersV2.listings.price', 'offersV2.listings.availability', 'offersV2.listings.isBuyBoxWinner', 'itemInfo.features'],
    }),
});
const data = await res.json().catch(() => ({}));
console.log(`GetItems HTTP ${res.status}`);
if (data.errors?.length) console.log('Errors:', JSON.stringify(data.errors, null, 2));
for (const it of data.itemsResult?.items ?? []) {
    const listing = it.offersV2?.listings?.find((l) => l.isBuyBoxWinner) ?? it.offersV2?.listings?.[0];
    console.log('\n' + it.asin, '|', it.itemInfo?.title?.displayValue);
    console.log('  image :', it.images?.primary?.large?.url ?? '(none)');
    console.log('  price :', listing?.price?.money?.displayAmount ?? 'null');
    console.log('  stock :', listing?.availability?.message ?? 'null');
    console.log('  mrp   :', listing?.price?.savingBasis?.money?.displayAmount ?? '(none)');
    for (const f of it.itemInfo?.features?.displayValues ?? []) console.log('  feat  :', f);
    console.log('  link  :', it.detailPageURL);
}
if (process.env.SHOW_RAW) console.log('\nRAW:', JSON.stringify(data, null, 2));
else console.log('\n(Add SHOW_RAW=1 to print the full response, which I need if the price or stock lines show null.)');
