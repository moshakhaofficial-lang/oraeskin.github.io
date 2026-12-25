// Long lists: show a first batch, then "Show more". Every item stays in the HTML (links remain crawlable);
// this only toggles visibility. `matches` is re-read on every refresh, so callers just change their filter and call it.
export function pagedList(opts: {
    cards: HTMLElement[];
    matches: (card: HTMLElement) => boolean;
    button: HTMLButtonElement;
    status: HTMLElement;
    empty: HTMLElement;
    noun: string;
    step?: number;
}) {
    const { cards, matches, button, status, empty, noun, step = 24 } = opts;
    let limit = step;

    const render = () => {
        let total = 0;
        for (const card of cards) {
            const ok = matches(card);
            if (ok) total++;
            card.style.display = ok && total <= limit ? '' : 'none';
        }
        const shown = Math.min(total, limit);
        status.textContent = `Showing ${shown} of ${total} ${noun}`;
        empty.style.display = total === 0 ? 'block' : 'none';
        button.hidden = shown >= total;
    };

    button.addEventListener('click', () => {
        limit += step;
        render();
    });
    render();

    /** Call after the search text or filter changes */
    return () => {
        limit = step;
        render();
    };
}
