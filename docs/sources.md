# Sources

All fee facts were read on the live pages in a browser on **30 Nov 2026**. Reviews supply the choice of topic only;
every number in the fee explainer comes from the official pages below.

| # | Source | Used for |
|---|---|---|
| 1 | [Groww on Google Play](https://play.google.com/store/apps/details?id=com.nextbillion.groww) | Public reviews, 7 Sep to 29 Nov 2026 (`ingestion/fetch_reviews.py`) |
| 2 | [Groww Help: What are DP charges?](https://groww.in/help/stocks/sx-margin/what-are-dp-charges-depository-participant-charges-1) | ₹3.50 depository + ₹16.50 Groww per sell; ₹3.25 for women; Groww fee waived under ₹100; GST on top |
| 3 | [CDSL: DP tariff](https://www.cdslindia.com/DP/CurrentDPs.html) | Flat ₹3.50 per debit transaction since 1 Oct 2024; ₹0.25 discount for women first holders |
| 4 | [Groww Help: Are DP charges per stock or per order?](https://groww.in/help/stocks/searchable/are-dp-charges-per-stock-or-per-order) | Charged per sell order, not per share |
| 5 | [Groww: Brokerage charges and pricing](https://groww.in/pricing) | Brokerage ₹20 or 0.1% (min ₹5); DP ₹0 for intraday; STT, stamp duty, GST. **Explainer link 1** |
| 6 | [Groww Help: Where can I see the fees I've been charged?](https://groww.in/help/stocks/sx-pricing/where-can-i-see-the-fees-i-ve-been-charged--43) | Charges appear after the end-of-day bill (All Transactions) and in the contract note. **Explainer link 2** |

## Conflict noted
Groww's pricing page lists the NSE exchange transaction charge as 0.00307%, while the help article on report
charges lists 0.00297%. The explainer does not quote this rate; it refers to "exchange fees" generally.
