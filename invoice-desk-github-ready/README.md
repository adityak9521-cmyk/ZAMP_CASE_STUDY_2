# Invoice Desk — Zamp PS-1

A runnable invoice-to-decision workflow for the ASA take-home case. The application accepts PDF invoices, extracts fields, applies deterministic AP controls, shows a live run view, and stores an audit history.

## Run locally
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python make_samples.py
python test_rules.py
streamlit run app.py
```

## AI extraction (optional but required for scanned/unfamiliar layouts)
Set `GEMINI_API_KEY` in your environment. Optionally set `GEMINI_MODEL` to a currently available model in Google AI Studio. The app uses Gemini vision on the uploaded PDF. If the call fails, the workflow fails closed and does not approve.
Without a key, the app uses a deterministic text-layer parser intended for included demo invoices and similar text PDFs. Image-only scanned PDFs require Gemini.

## Demo order
1. Reset demo data.
2. Happy path — expected APPROVE.
3. Disguised duplicate — expected REJECT.
4. Split PO A, then B — both APPROVE.
5. Split PO C — expected REVIEW because cumulative approved billing exceeds PO balance.
6. Changed bank account — expected REVIEW.
7. Scan/no PO — expected REVIEW with a suggested PO when vision extraction is enabled.

## Important implementation notes / limitations
- All data is fictitious. Do not upload real vendor bank details to a public demo.
- Decision rules are deterministic; AI is used only for document reading.
- The current build uses local SQLite. Streamlit Community Cloud storage can reset on restart; production should use managed Postgres.
- The review queue records an action and note but this demo's reviewer action does not rewrite the original automated decision or reserve PO balance.
- Gmail intake is not wired in this version. The case brief permits manual PDF upload; inbox integration can be added after credentials and testing.
- The included sample PDFs are text-based. Scanned-PDF extraction requires a configured Gemini API key; the double-read scan check is not implemented in this starter.
- Multi-invoice PDFs, credit notes and password-protected PDFs are not supported.
- For production: authentication, tenant isolation, immutable audit log, webhook intake, goods-receipt matching, segregation of duties, and persistent database are required.
