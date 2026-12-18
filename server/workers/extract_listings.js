() => {
  const results = [];

  const containers = document.querySelectorAll(
    'article, li.listing, div.listing-item, ' +
    'div[class*="auction"], div[class*="listing"], ' +
    'section.listings > div, main li, .property-list > *'
  );

  containers.forEach(card => {
    const text = card.innerText || '';

    if (!text.includes('₹') && !text.includes('Rs')) return;

    const months = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
    const hasMonth = months.some(m => text.includes(m));
    if (!hasMonth) return;

    // Title: first heading or link
    const titleEl = card.querySelector('h2, h3, h4, a[href*="listing"], a[href*="auction"], .title');
    let title = titleEl ? titleEl.innerText.trim() : '';
    // Remove leading date-box artefacts like "Jan\n18"
    title = title.replace(/^(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s*\d{0,2}\s*/i, '').trim();
    if (!title || title.length < 4) return;

    // Bank name: second meaningful text block
    const paras = card.querySelectorAll('p, span, div');
    let bank = '';
    for (const p of paras) {
      const t = p.innerText.trim();
      if (
        t.length > 4 && t !== title &&
        !t.includes('₹') && !t.includes('Auction') &&
        !t.includes('Apply') && !t.startsWith('ID') &&
        !t.includes('Share') && !t.includes('EMD') &&
        !t.includes('Reserve') && !t.includes('Free to view')
      ) {
        bank = t;
        break;
      }
    }

    // All prices on the card (₹ X,XX,XXX)
    const priceMatches = [...text.matchAll(/₹\s*([\d,]+(?:\.\d+)?)/g)];
    const prices = priceMatches
      .map(m => parseInt(m[1].replace(/,/g, '')))
      .filter(p => p > 0)
      .sort((a, b) => b - a);
    const basePrice = prices[0] || 0;
    const emd = prices.length > 1 ? prices[prices.length - 1] : Math.round(basePrice * 0.1);

    // Auction date: "Auction 18 Jan 2027" or "Auction 5 Jan 2027, 3:30 pm"
    const auctionMatch = text.match(/Auction\s+(\d{1,2}\s+\w+\s+\d{4})/i);
    const auctionDate = auctionMatch ? auctionMatch[1].trim() : '';

    // Apply by date
    const applyMatch = text.match(/Apply\s+by\s+(\d{1,2}\s+\w+\s+\d{4})/i);
    const applyBy = applyMatch ? applyMatch[1].trim() : auctionDate;

    // Listing ID
    const idMatch = text.match(/ID\s+(\d{5,})/);
    const listingId = idMatch ? idMatch[1] : '';

    // Detail link
    const linkEl = card.querySelector('a[href]');
    const href = linkEl ? linkEl.href : '';

    if (basePrice > 0) {
      results.push({
        title,
        bank,
        basePrice,
        emd,
        auctionDate,
        applyBy,
        listingId,
        href,
        fullText: text.substring(0, 400)
      });
    }
  });

  return results;
}
