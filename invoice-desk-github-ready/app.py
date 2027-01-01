
import streamlit as st
import tempfile
import os
import json
import hashlib
import pandas as pd

from extract import extract_invoice
from rules import decide, POS
import db


# ==================================================
# 1. PAGE CONFIGURATION
# ==================================================

st.set_page_config(
    page_title="Invoice Desk | Zamp",
    page_icon="▦",
    layout="wide"
)

db.init()

st.markdown("""
<style>
.block-container {
    padding-top: 1.4rem;
    max-width: 1450px;
}

[data-testid="stMetric"] {
    background: #f7f9fc;
    border: 1px solid #e7ebf2;
    padding: 14px;
    border-radius: 12px;
}

.stage {
    padding: 9px 12px;
    border: 1px solid #e5e9f0;
    border-radius: 9px;
    margin: 5px 0;
    background: #fbfcfe;
}
</style>
""", unsafe_allow_html=True)


# ==================================================
# 2. APPLICATION HEADER
# ==================================================

st.title("▦ Invoice Desk")

st.caption(
    "AP control centre · Invoice-to-decision workflow · "
    "AI reads the document; deterministic rules decide what happens next."
)


# ==================================================
# 3. SIDEBAR NAVIGATION
# ==================================================

runs = db.all_runs()

with st.sidebar:

    st.markdown("### Workspace")

    page = st.radio(
        "Navigate",
        [
            "Process invoice",
            "Dashboard",
            "Review queue",
            "Rulebook"
        ]
    )

    st.divider()

    st.markdown("**Environment**")

    st.write(
        "Gemini extraction: "
        + (
            "Connected"
            if os.getenv("GEMINI_API_KEY")
            else "Not configured"
        )
    )

    st.caption(
        "Readable PDFs use the deterministic text-layer parser. "
        "Scanned PDFs require Gemini."
    )

    if st.button("Reset demo data", type="secondary"):

        db.reset()

        st.session_state.pop("last_result", None)
        st.session_state.pop("last_raw_text", None)
        st.session_state.pop("last_source", None)

        st.rerun()

    st.caption(
        "Demo dataset only · Fictitious vendor and bank data"
    )


# ==================================================
# 4. PROCESS INVOICE PAGE
# ==================================================

if page == "Process invoice":

    st.markdown("## Process an invoice")

    st.write(
        "Upload a PDF or run one of the prepared test scenarios."
    )

    samples = {
        "Happy path — Apex / PO-1001":
            "samples/01_happy.pdf",

        "Disguised duplicate — APX/0101":
            "samples/02_duplicate_scan.pdf",

        "Split PO A — BlueLine":
            "samples/03_split_a.pdf",

        "Split PO B — BlueLine":
            "samples/04_split_b.pdf",

        "Split PO C — overrun":
            "samples/05_split_c.pdf",

        "Changed bank account":
            "samples/06_bank_change.pdf",

        "Scanned invoice, no PO":
            "samples/07_scan_no_po.pdf"
    }

    col1, col2 = st.columns(2)

    with col1:

        sample = st.selectbox(
            "Choose a demo scenario",
            ["— Select a scenario —"] + list(samples.keys())
        )

        uploaded = st.file_uploader(
            "Or upload an invoice PDF",
            type=["pdf"]
        )

    with col2:

        st.info("""
        **Decision hierarchy**

        REJECT → HOLD → REVIEW → APPROVE

        All triggered findings remain visible in the audit trail.
        """)

    run = st.button(
        "Run invoice checks",
        type="primary",
        disabled=(
            not uploaded
            and sample == "— Select a scenario —"
        )
    )


    # --------------------------------------------------
    # 4A. INVOICE PROCESSING
    # --------------------------------------------------

    if run:

        path = None
        filename = ""

        # Clear previous run's results
        st.session_state.pop("last_result", None)
        st.session_state.pop("last_raw_text", None)
        st.session_state.pop("last_source", None)

        # Save uploaded file temporarily
        if uploaded:

            filename = uploaded.name

            with tempfile.NamedTemporaryFile(
                delete=False,
                suffix=".pdf"
            ) as f:

                f.write(uploaded.getvalue())
                path = f.name

        else:

            path = samples[sample]
            filename = os.path.basename(path)


        st.markdown("### Live run")

        progress = st.progress(0)

        status = st.status(
            "Workflow running...",
            expanded=True
        )

        try:

            # STEP 1: INTAKE

            status.write("✓ 1 · Intake and file validation")

            if not os.path.exists(path):

                raise FileNotFoundError(
                    f"Invoice file not found: {path}"
                )

            with open(path, "rb") as f:
                file_bytes = f.read()

            file_hash = hashlib.sha256(
                file_bytes
            ).hexdigest()

            progress.progress(15)


            # STEP 2: EXTRACTION

            status.write(
                "⏳ 2 · Extracting invoice information"
            )

            extracted, raw, source = extract_invoice(path)

            # Save raw PDF text for diagnostics
            st.session_state["last_raw_text"] = (
                str(raw) if raw is not None else ""
            )

            st.session_state["last_source"] = (
                str(source) if source is not None else "Unknown"
            )

            status.write(
                "✓ 2 · Invoice extraction completed"
            )

            progress.progress(40)


            # STEP 3: PREPARE EXTRACTED DATA

            extracted["file_hash"] = file_hash

            if not extracted.get("invoice_date"):
                extracted["invoice_date"] = None

            status.write(
                "✓ 3 · Extraction output prepared"
            )

            progress.progress(50)


            # STEP 4: LOAD APPROVED INVOICE HISTORY

            status.write(
                "⏳ 4 · Loading vendor and invoice history"
            )

            history = []
            approved = {}

            for prior_run in db.all_runs():

                if prior_run["decision"] == "APPROVE":

                    prior_data = json.loads(
                        prior_run["extracted"]
                    )

                    history.append({

                        "vendor": prior_run["vendor"],

                        "invoice_no": prior_run["invoice_no"],

                        "total": prior_run["total"],

                        "date": prior_data.get("invoice_date"),

                        "hash": prior_data.get("file_hash"),

                        "po": prior_run.get("po")

                    })

                    if prior_run.get("po"):

                        approved[prior_run["po"]] = (
                            approved.get(prior_run["po"], 0)
                            + (prior_data.get("subtotal") or 0)
                        )

            progress.progress(65)


            # STEP 5: APPLY BUSINESS RULES

            status.write(
                "⏳ 5 · Applying deterministic validation rules"
            )

            decision, findings, vendor, po = decide(
                extracted,
                history,
                approved
            )

            progress.progress(85)


            # STEP 6: SAVE AUDIT RECORD

            status.write(
                "⏳ 6 · Saving invoice decision and audit trail"
            )

            row = {

                "filename": filename,

                "decision": decision,

                "vendor": (
                    vendor
                    or extracted.get("vendor_name")
                ),

                "invoice_no": extracted.get("invoice_number"),

                "total": extracted.get("total"),

                "po": (
                    po["po"]
                    if po
                    else extracted.get("po_number")
                ),

                "extracted": extracted,

                "findings": findings,

                "source": source

            }

            db.save(row)

            st.session_state["last_result"] = row

            progress.progress(100)

            status.update(
                label="Workflow completed",
                state="complete"
            )


        except Exception as e:

            status.update(
                label="Workflow stopped safely",
                state="error"
            )

            st.error(
                f"Extraction / processing error: {e}. "
                "No invoice was approved."
            )


        finally:

            # Delete temporary uploaded PDF
            if (
                uploaded
                and path
                and os.path.exists(path)
            ):

                os.unlink(path)


    # --------------------------------------------------
    # 4B. EXTRACTION DIAGNOSTICS
    # --------------------------------------------------

    if st.session_state.get("last_raw_text") is not None:

        st.divider()

        st.markdown("### Extraction diagnostics")

        st.write(
            "**Extraction method:**",
            st.session_state.get("last_source", "Unknown")
        )

        with st.expander(
            "DEBUG: View raw text extracted from PDF",
            expanded=False
        ):

            raw_text = st.session_state.get(
                "last_raw_text",
                ""
            )

            if raw_text.strip():

                st.caption(
                    "This is the text extracted from the PDF. "
                    "It can be used to troubleshoot missing fields."
                )

                st.code(raw_text)

            else:

                st.warning(
                    "No readable text layer was found. "
                    "This PDF may be scanned."
                )


    # --------------------------------------------------
    # 4C. FINAL DECISION DISPLAY
    # --------------------------------------------------

    if "last_result" in st.session_state:

        r = st.session_state["last_result"]

        st.divider()

        st.markdown("### Decision")

        decision = r["decision"]

        # Native Streamlit decision indicators
        if decision == "APPROVE":

            st.success(
                "FINAL OUTCOME: APPROVE",
                icon="✅"
            )

        elif decision == "REVIEW":

            st.warning(
                "FINAL OUTCOME: REVIEW",
                icon="⚠️"
            )

        elif decision == "HOLD":

            st.info(
                "FINAL OUTCOME: HOLD",
                icon="ℹ️"
            )

        elif decision == "REJECT":

            st.error(
                "FINAL OUTCOME: REJECT",
                icon="🚫"
            )

        st.caption(
            f"{r['filename']} · Extraction method: {r['source']}"
        )


        # Extracted fields and findings
        col1, col2 = st.columns(2)

        with col1:

            st.markdown("**Extracted fields**")

            st.json({
                key: value
                for key, value in r["extracted"].items()
                if key != "file_hash"
            })


        with col2:

            st.markdown("**Rule findings**")

            for finding in r["findings"]:

                with st.container(border=True):

                    st.markdown(
                        f"**{finding['rule']} · "
                        f"{finding['status']}**"
                    )

                    st.write(
                        finding["message"]
                    )


        # Vendor follow-up draft for HOLD
        if decision == "HOLD":

            st.markdown("**Vendor follow-up draft**")

            st.text_area(
                "Email draft",

                f"""Subject: Information required for invoice {r.get('invoice_no') or '[invoice number]'}

Hello {r.get('vendor') or 'Vendor'},

We are unable to complete processing because required invoice information is missing. Please share a corrected invoice with the missing details.

Regards,
Accounts Payable""",

                height=150
            )


# ==================================================
# 5. DASHBOARD PAGE
# ==================================================

elif page == "Dashboard":

    st.markdown("## Operations dashboard")

    df = pd.DataFrame(runs)

    if df.empty:

        st.info(
            "No runs yet. Process an invoice to populate the dashboard."
        )

    else:

        # KEY METRICS

        col1, col2, col3, col4 = st.columns(4)

        col1.metric(
            "Invoices processed",
            len(df)
        )

        col2.metric(
            "Approved",
            (df["decision"] == "APPROVE").sum()
        )

        col3.metric(
            "Needs attention",
            df["decision"].isin(
                ["REVIEW", "HOLD"]
            ).sum()
        )

        approved_value = (
            df[df["decision"] == "APPROVE"]["total"]
            .fillna(0)
            .sum()
        )

        col4.metric(
            "Approved value",
            f"₹{approved_value:,.0f}"
        )


        # DECISION MIX

        st.markdown("### Decision mix")

        st.bar_chart(
            df["decision"].value_counts()
        )


        # RUN HISTORY

        st.markdown("### Run history")

        st.dataframe(
            df[
                [
                    "id",
                    "created",
                    "filename",
                    "vendor",
                    "invoice_no",
                    "total",
                    "po",
                    "decision",
                    "reviewed"
                ]
            ],

            use_container_width=True,
            hide_index=True
        )


    # PURCHASE ORDER BALANCES

    st.markdown("### Purchase order balances")

    approved = {}

    for r in runs:

        if (
            r["decision"] == "APPROVE"
            and r["po"]
        ):

            prior_data = json.loads(
                r["extracted"]
            )

            approved[r["po"]] = (
                approved.get(r["po"], 0)
                + (prior_data.get("subtotal") or 0)
            )


    po_df = pd.DataFrame([

        {
            "PO": p["po"],

            "Vendor": p["vendor"],

            "Original": p["amount"],

            "Approved": approved.get(p["po"], 0),

            "Remaining": (
                p["amount"]
                - approved.get(p["po"], 0)
            )

        }

        for p in POS

    ])

    st.dataframe(
        po_df,
        use_container_width=True,
        hide_index=True
    )


# ==================================================
# 6. REVIEW QUEUE PAGE
# ==================================================

elif page == "Review queue":

    st.markdown("## Human review queue")

    pending = [

        r for r in runs

        if r["decision"] in ["REVIEW", "HOLD"]

    ]

    if not pending:

        st.success(
            "No invoices waiting for review."
        )


    for r in pending:

        with st.expander(
            f"#{r['id']} · {r['filename']} · {r['decision']}"
        ):

            st.write(
                "Vendor:",
                r["vendor"],
                "| Invoice:",
                r["invoice_no"],
                "| Total:",
                r["total"]
            )

            findings = json.loads(
                r["findings"]
            )

            for finding in findings:

                st.write(
                    f"**{finding['rule']} — "
                    f"{finding['status']}** · "
                    f"{finding['message']}"
                )


            action = st.selectbox(
                "Reviewer action",

                [
                    "Approve",
                    "Reject",
                    "Request vendor correction"
                ],

                key=f"a{r['id']}"
            )

            note = st.text_input(
                "Required audit note",
                key=f"n{r['id']}"
            )

            if st.button(
                "Save review",
                key=f"s{r['id']}",
                disabled=not note.strip()
            ):

                db.review(
                    r["id"],
                    action,
                    note
                )

                st.success(
                    "Review action saved to audit trail."
                )

                st.rerun()


# ==================================================
# 7. RULEBOOK PAGE
# ==================================================

elif page == "Rulebook":

    st.markdown("## Decision rulebook")

    rules = [

        (
            "R1",
            "Required fields",
            "Missing vendor, invoice number, date or total → HOLD"
        ),

        (
            "R2",
            "Arithmetic & extraction verification",
            "Mismatch or unstable reading → REVIEW"
        ),

        (
            "R3",
            "Vendor identity",
            "Approved vendor match ≥90; 75–89 REVIEW; "
            "lower/unapproved REJECT"
        ),

        (
            "R4",
            "Bank account",
            "Mismatch against vendor master → REVIEW"
        ),

        (
            "R5",
            "Duplicate invoice",
            "Same file or normalised invoice number → REJECT"
        ),

        (
            "R6",
            "Near duplicate",
            "Same vendor and amount within 7 days, "
            "different number → REVIEW"
        ),

        (
            "R7",
            "PO reference",
            "Wrong vendor/closed PO → REVIEW; "
            "unknown PO → HOLD"
        ),

        (
            "R8",
            "PO inference",
            "No reference: exactly one fit → REVIEW with suggestion; "
            "otherwise HOLD"
        ),

        (
            "R9",
            "Currency",
            "Mismatch with PO → REVIEW"
        ),

        (
            "R10",
            "PO balance",
            "Over remaining balance + tolerance → REVIEW"
        )

    ]

    st.table(
        pd.DataFrame(
            rules,
            columns=[
                "Rule",
                "Control",
                "Failure behaviour"
            ]
        )
    )

    st.caption(
        "Tolerance = lower of 2% of PO value or ₹5,000. "
        "Part invoices are allowed. "
        "Decision precedence: REJECT > HOLD > REVIEW > APPROVE."
    )
