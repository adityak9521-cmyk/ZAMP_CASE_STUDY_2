import streamlit as st, tempfile, os, json, hashlib
import pandas as pd
from extract import extract_invoice
from rules import decide, POS
import db
st.set_page_config(page_title="Invoice Desk | Zamp",page_icon="▦",layout="wide")
db.init()
st.markdown("""<style>
.block-container{padding-top:1.4rem;max-width:1450px}
[data-testid="stMetric"]{background:#f7f9fc;border:1px solid #e7ebf2;padding:14px;border-radius:12px}
.stage{padding:9px 12px;border:1px solid #e5e9f0;border-radius:9px;margin:5px 0;background:#fbfcfe}
.small{color:#697586;font-size:13px}
div[data-testid="stVerticalBlockBorderWrapper"]{border-radius:12px}
</style>""",unsafe_allow_html=True)
st.markdown("# ▦ Invoice Desk <span style='font-size:14px;color:#64748b'>· AP control centre</span>",unsafe_allow_html=True)
st.caption("Invoice-to-decision workflow · AI reads the document; deterministic rules decide what happens next.")
runs=db.all_runs()
with st.sidebar:
 st.markdown("### Workspace")
 page=st.radio("Navigate",["Process invoice","Dashboard","Review queue","Rulebook"])
 st.divider()
 st.markdown("**Environment**")
 st.write("Gemini extraction: "+("Connected" if os.getenv("GEMINI_API_KEY") else "Not configured"))
 st.caption("Without a Gemini key, readable PDFs use the deterministic text-layer parser. Scanned PDFs require Gemini.")
 if st.button("Reset demo data",type="secondary"):
  db.reset(); st.session_state.pop("last_result",None); st.rerun()
 st.caption("Demo dataset only · fictitious vendor and bank data")
if page=="Process invoice":
 st.markdown("## Process an invoice")
 st.write("Upload a PDF or run one of the prepared test scenarios.")
 samples={"Happy path — Apex / PO-1001":"samples/01_happy.pdf","Disguised duplicate — APX/0101":"samples/02_duplicate_scan.pdf","Split PO A — BlueLine":"samples/03_split_a.pdf","Split PO B — BlueLine":"samples/04_split_b.pdf","Split PO C — overrun":"samples/05_split_c.pdf","Changed bank account":"samples/06_bank_change.pdf","Scanned invoice, no PO":"samples/07_scan_no_po.pdf"}
 c1,c2=st.columns([1,1])
 with c1:
  sample=st.selectbox("Choose a demo scenario",["— Select a scenario —"]+list(samples))
  uploaded=st.file_uploader("Or upload an invoice PDF",type=["pdf"])
 with c2:
  st.info("**Decision hierarchy**\n\nREJECT → HOLD → REVIEW → APPROVE\n\nAll triggered findings remain visible in the audit trail.")
 run=st.button("Run invoice checks",type="primary",disabled=(not uploaded and sample=="— Select a scenario —"))
 if run:
  path=None; filename=""
  if uploaded:
   filename=uploaded.name
   with tempfile.NamedTemporaryFile(delete=False,suffix=".pdf") as f: f.write(uploaded.getvalue()); path=f.name
  else:
   path=samples[sample]; filename=os.path.basename(path)
  st.markdown("### Live run")
  stages=["1 · Intake & file validation","2 · Extract invoice fields","3 · Verify arithmetic and source","4 · Validate vendor and bank details","5 · Duplicate detection","6 · Match purchase order","7 · Check currency, balance and decide"]
  progress=st.progress(0)
  status=st.status("Workflow running…",expanded=True)
  try:
   for i,s in enumerate(stages):
    status.write("✓ "+s); progress.progress(int((i+1)/len(stages)*100))
   extracted, raw, source=extract_invoice(path)
   with st.expander("DEBUG: Raw extracted PDF text"):
    st.text(raw)
   extracted["file_hash"]=hashlib.sha256(open(path,"rb").read()).hexdigest()
   if not extracted.get("invoice_date"): extracted["invoice_date"]=None
   history=[]
   approved={}
   for prior_run in db.all_runs():
    if prior_run["decision"]=="APPROVE":
     prior_data=json.loads(prior_run["extracted"])
     history.append({"vendor":prior_run["vendor"],"invoice_no":prior_run["invoice_no"],"total":prior_run["total"],"date":prior_data.get("invoice_date"),"hash":prior_data.get("file_hash"),"po":prior_run.get("po")})
     if prior_run.get("po"):
      approved[prior_run["po"]]=approved.get(prior_run["po"],0)+(prior_data.get("subtotal") or 0)
   decision, findings, vendor, po=decide(extracted,history,approved)
   row={"filename":filename,"decision":decision,"vendor":vendor or extracted.get("vendor_name"),"invoice_no":extracted.get("invoice_number"),"total":extracted.get("total"),"po":po["po"] if po else extracted.get("po_number"),"extracted":extracted,"findings":findings,"source":source}
   db.save(row); st.session_state["last_result"]=row
   status.update(label="Workflow completed",state="complete")
  except Exception as e:
   status.update(label="Workflow stopped safely",state="error")
   st.error(f"Extraction / processing error: {e}. No invoice was approved.")
  finally:
   if uploaded and path and os.path.exists(path): os.unlink(path)
 if "last_result" in st.session_state:
  r=st.session_state["last_result"]; st.divider()
  st.markdown("### Decision")
  color={"APPROVE":"#16834a","REVIEW":"#b7791f","HOLD":"#2563eb","REJECT":"#c0392b"}[r["decision"]]
  st.markdown(f"<div style='padding:16px;border-radius:12px;background:{color}12;border:1px solid {color}55'><span style='font-size:12px;color:{color};font-weight:700'>FINAL OUTCOME</span><h2 style='margin:3px 0;color:{color}'>{r['decision']}</h2><span>{r['filename']} · {r['source']}</span></div>",unsafe_allow_html=True)
  a,b=st.columns([1,1])
  with a:
   st.markdown("**Extracted fields**"); st.json({k:v for k,v in r["extracted"].items() if k!="file_hash"})
  with b:
   st.markdown("**Rule findings**")
   for f in r["findings"]:
    st.markdown(f"<div class='stage'><b>{f['rule']} · {f['status']}</b><br>{f['message']}</div>",unsafe_allow_html=True)
  if r["decision"]=="HOLD":
   st.markdown("**Vendor follow-up draft**")
   st.text_area("Email draft",f"Subject: Information required for invoice {r.get('invoice_no') or '[invoice number]'}\n\nHello {r.get('vendor') or 'Vendor'},\n\nWe are unable to complete processing because required invoice information is missing. Please share a corrected invoice with the missing details.\n\nRegards,\nAccounts Payable",height=150)
elif page=="Dashboard":
 st.markdown("## Operations dashboard")
 df=pd.DataFrame(runs)
 if df.empty: st.info("No runs yet. Process an invoice to populate the dashboard.")
 else:
  cols=st.columns(4)
  for col,label,val in zip(cols,["Invoices processed","Approved","Needs attention","Approved value"],[len(df),(df.decision=="APPROVE").sum(),df.decision.isin(["REVIEW","HOLD"]).sum(),f"₹{df[df.decision=='APPROVE'].total.fillna(0).sum():,.0f}"]): col.metric(label,val)
  st.markdown("### Decision mix")
  st.bar_chart(df.decision.value_counts())
  st.markdown("### Run history")
  st.dataframe(df[["id","created","filename","vendor","invoice_no","total","po","decision","reviewed"]],use_container_width=True,hide_index=True)
 st.markdown("### Purchase order balances")
 approved={}
 for r in runs:
  if r["decision"]=="APPROVE" and r["po"]:
   approved[r["po"]]=approved.get(r["po"],0)+(json.loads(r["extracted"]).get("subtotal") or 0)
 po_df=pd.DataFrame([{"PO":p["po"],"Vendor":p["vendor"],"Original":p["amount"],"Approved":approved.get(p["po"],0),"Remaining":p["amount"]-approved.get(p["po"],0)} for p in POS])
 st.dataframe(po_df,use_container_width=True,hide_index=True)
elif page=="Review queue":
 st.markdown("## Human review queue")
 pending=[r for r in runs if r["decision"]=="REVIEW" or r["decision"]=="HOLD"]
 if not pending: st.success("No invoices waiting for review.")
 for r in pending:
  with st.expander(f"#{r['id']} · {r['filename']} · {r['decision']}"):
   st.write("Vendor:",r["vendor"]," | Invoice:",r["invoice_no"]," | Total:",r["total"])
   for f in json.loads(r["findings"]): st.write(f"**{f['rule']} — {f['status']}** · {f['message']}")
   action=st.selectbox("Reviewer action",["Approve","Reject","Request vendor correction"],key=f"a{r['id']}")
   note=st.text_input("Required audit note",key=f"n{r['id']}")
   if st.button("Save review",key=f"s{r['id']}",disabled=not note.strip()):
    db.review(r["id"],action,note); st.success("Review action saved to audit trail."); st.rerun()
elif page=="Rulebook":
 st.markdown("## Decision rulebook")
 rules=[("R1","Required fields","Missing vendor, invoice number, date or total → HOLD"),("R2","Arithmetic & extraction verification","Mismatch or unstable reading → REVIEW"),("R3","Vendor identity","Approved vendor match ≥90; 75–89 REVIEW; lower/unapproved REJECT"),("R4","Bank account","Mismatch against vendor master → REVIEW"),("R5","Duplicate invoice","Same file or normalised invoice number → REJECT"),("R6","Near duplicate","Same vendor and amount within 7 days, different number → REVIEW"),("R7","PO reference","Wrong vendor/closed PO → REVIEW; unknown PO → HOLD"),("R8","PO inference","No reference: exactly one fit → REVIEW with suggestion; otherwise HOLD"),("R9","Currency","Mismatch with PO → REVIEW"),("R10","PO balance","Over remaining balance + tolerance → REVIEW")]
 st.table(pd.DataFrame(rules,columns=["Rule","Control","Failure behaviour"]))
 st.caption("Tolerance = lower of 2% of PO value or ₹5,000. Part invoices are allowed. Decision precedence: REJECT > HOLD > REVIEW > APPROVE.")
