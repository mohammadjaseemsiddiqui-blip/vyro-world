# Currency Converter (free utility)
- What it does: converts between USD, EUR, GBP, PKR, AED, SAR, INR, CAD, AUD.
- How: live rates from the free keyless API `https://open.er-api.com/v6/latest/USD` (ExchangeRate-API free endpoint, no key/account). If the feed is unreachable, it falls back to static rates captured 6 Dec 2026 from the same source, clearly labelled "OFFLINE FALLBACK — not live".
- Test (6 Dec 2026): `curl open.er-api.com/v6/latest/USD` → HTTP 200, `result: success`, `time_last_update_utc: Sun, 06 Dec 2026 00:02:31 +0000`. Conversion math verified in Node (see `../TEST-NOTES.md`).
- Note: rates are indicative mid-market rates, not a payment quote. No server, no keys, $0.
