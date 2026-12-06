# Invoice Generator (free utility)
- What it does: build an invoice — from/bill-to, invoice number, date, line items (qty × unit price), tax %, subtotal/tax/total, print or save as PDF via the browser.
- How: pure client-side JavaScript. Nothing is uploaded or stored.
- Test (6 Dec 2026): default items 2×25 + 1×50 = subtotal 100.00, tax 0% → total 100.00. Logic verified in Node (see `../TEST-NOTES.md`).
