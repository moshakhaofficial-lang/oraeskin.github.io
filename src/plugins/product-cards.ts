// Adds a product card under each guide heading that reviews a product we have data for,
// so image, score, price and pros/cons come from src/data/products.ts and cannot disagree.
import fs from 'node:fs';
import { PRODUCTS, approxUnitPrice, shownPrice } from '../data/products.ts';
import { getAmazonAffiliateUrl } from '../config/site.ts';

const el = (tagName: string, properties: any, ...children: any[]) => ({
    type: 'element', tagName, properties,
    children: children.filter(Boolean).map(c => (typeof c === 'string' ? { type: 'text', value: c } : c)),
});
const textOf = (n: any): string => (n.type === 'text' ? n.value : (n.children || []).map(textOf).join(''));
const firstAsin = (n: any): string | undefined => {
    const m = n.tagName === 'a' && String(n.properties?.href || '').match(/amazon\.in\/dp\/([A-Z0-9]{10})/i);
    if (m) return m[1];
    for (const c of n.children || []) { const a = firstAsin(c); if (a) return a; }
};
const hasTable = (n: any): boolean => n.tagName === 'table' || (n.children || []).some(hasTable);

// Ignores accents (Lakmé/Lakmē) and curly apostrophes (Re’equil)
const plain = (s: string) => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/’/g, "'").toLowerCase();

function card(p: (typeof PRODUCTS)[number], withProsCons: boolean) {
    const unit = p.size.match(/^([\d.]+)\s*(ml|g)\b/i);
    const price = `${p.priceEst} · ${p.size}` + (unit ? ` · ${approxUnitPrice(shownPrice(p) / Number(unit[1]))}/${unit[2]}` : '');
    const row = (label: string, value: string) => el('p', { className: ['pc-row'] }, el('strong', {}, `${label}: `), value);
    return el('div', { className: ['guide-card'] },
        el('img', { src: p.image, alt: `${p.brand} ${p.name}`, width: 120, height: 120, loading: 'lazy' }),
        el('div', { className: ['pc-info'] },
            el('p', { className: ['pc-score'] }, `OraeSkin Score ${p.oraeSkinScore.toFixed(1)}/10`),
            row('Best for', p.bestFor),
            row('Price', `${price} (checked ${p.lastPriceChecked})`),
            withProsCons && row('Pros', p.pros.slice(0, 2).join('; ')),
            withProsCons && row('Con', p.cons[0]),
            withProsCons && row('Skip it if', p.avoidIf),
            el('a', {
                className: ['pc-buy'], href: getAmazonAffiliateUrl(p.asin), target: '_blank',
                rel: 'nofollow sponsored noopener', dataPlacement: 'guide_card', dataProduct: p.id,
            }, `Check price on Amazon · ${p.priceEst}`),
        ),
    );
}

// Products without a record in products.ts: the card repeats the guide's own comparison table row. No score.
type Row = Record<string, string>;
function tableRows(n: any, rows = new Map<string, Row>()) {
    if (n.tagName === 'table') {
        const trs: any[] = [];
        const walk = (x: any) => (x.tagName === 'tr' ? trs.push(x) : (x.children || []).forEach(walk));
        walk(n);
        const cells = (tr: any) => tr.children.filter((c: any) => c.type === 'element');
        const headers = trs.length ? cells(trs[0]).map((c: any) => textOf(c).trim().toLowerCase()) : [];
        for (const tr of trs.slice(1)) {
            const asin = firstAsin(tr);
            if (asin) rows.set(asin, Object.fromEntries(cells(tr).map((c: any, i: number) => [headers[i], textOf(c).trim()])));
        }
    } else (n.children || []).forEach((c: any) => tableRows(c, rows));
    return rows;
}

function tableCard(asin: string, r: Row) {
    const image = `/images/products/item-${asin}.jpg`;
    const row = (label: string, value?: string) => value && el('p', { className: ['pc-row'] }, el('strong', {}, `${label}: `), value);
    return el('div', { className: ['guide-card'] },
        fs.existsSync(`public${image}`) && el('img', { src: image, alt: r.product || '', width: 120, height: 120, loading: 'lazy' }),
        el('div', { className: ['pc-info'] },
            row('Best for', r['best for']),
            row(r['key actives'] ? 'Key actives' : 'Key features', r['key actives'] || r['key features']),
            row('Price', r.price),
            el('a', {
                className: ['pc-buy'], href: getAmazonAffiliateUrl(asin), target: '_blank',
                rel: 'nofollow sponsored noopener', dataPlacement: 'guide_card',
            }, 'Check price on Amazon'),
        ),
    );
}

export default function rehypeProductCards() {
    return (tree: any, file: any) => {
        if (!/[\\/]pages[\\/]blog[\\/]/.test(file?.path || '')) return;
        const nodes: any[] = tree.children;
        const rows = tableRows(tree);
        for (let i = 0; i < nodes.length; i++) {
            if (nodes[i].tagName !== 'h2') continue;
            let end = i + 1;
            while (end < nodes.length && nodes[end].tagName !== 'h2') end++;
            const section = nodes.slice(i + 1, end);
            if (section.some(hasTable)) continue;
            const asin = section.map(firstAsin).find(Boolean);
            const p = PRODUCTS.find(x => x.asin === asin && x.inStock);
            const listed = !p && asin ? rows.get(asin) : undefined;
            if (listed && plain(textOf(nodes[i])).includes(plain(listed.product || '').replace(/^the /, '').split(' ')[0])) {
                nodes.splice(i + 1, 0, tableCard(asin!, listed));
                continue;
            }
            // Only headings that name the product, not "How to choose" sections that happen to link one
            if (!p || !plain(textOf(nodes[i])).includes(plain(p.brand).replace(/^the /, ''))) continue;
            const hasPros = /\bpros\b/i.test(section.map(textOf).join(' '));
            nodes.splice(i + 1, 0, card(p, !hasPros));
        }
    };
}
