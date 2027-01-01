from datetime import date, timedelta
from rapidfuzz import fuzz
import re

VENDORS = {
 "Apex Industrial": {"gstin":"27AABCA1234F1Z5","bank":"000123456789","status":"approved"},
 "BlueLine Logistics": {"gstin":"27BBBLB2345G1Z6","bank":"000987654321","status":"approved"},
 "Crestview IT": {"gstin":"27CCCCC3456H1Z7","bank":"001112223333","status":"approved"},
}
POS = [
 {"po":"PO-1001","vendor":"Apex Industrial","amount":100000,"currency":"INR","status":"open"},
 {"po":"PO-1002","vendor":"BlueLine Logistics","amount":300000,"currency":"INR","status":"open"},
 {"po":"PO-1003","vendor":"Crestview IT","amount":75000,"currency":"INR","status":"open"},
 {"po":"PO-1004","vendor":"Apex Industrial","amount":42000,"currency":"INR","status":"open"},
]
PRIOR = [
 {"vendor":"Apex Industrial","invoice_no":"APX-101","total":118000,"date":"2026-12-01","hash":"prior-apx"},
]
SEVERITY={"APPROVE":0,"REVIEW":1,"HOLD":2,"REJECT":3}
def norm_invoice(s):
    return re.sub(r'(?<=[A-Z])0+(?=\d)', '', re.sub(r'[^A-Z0-9]','',str(s or '').upper())).lstrip('0')
def decide(inv, history=None, approved_totals=None):
    history=PRIOR if history is None else history
    approved_totals=approved_totals or {}
    findings=[]
    def add(rule, status, message): findings.append({"rule":rule,"status":status,"message":message})
    required=["vendor_name","invoice_number","invoice_date","total"]
    missing=[x for x in required if inv.get(x) in (None,"")]
    if missing: add("R1","HOLD","Missing critical fields: "+", ".join(missing))
    # Arithmetic
    sub=inv.get("subtotal"); tax=inv.get("tax"); total=inv.get("total")
    if sub is not None and tax is not None and total is not None and abs(float(sub)+float(tax)-float(total))>1:
        add("R2","REVIEW",f"Arithmetic mismatch: subtotal + tax != total ({sub}+{tax} vs {total}).")
    if inv.get("verification_error"): add("R2","REVIEW",inv["verification_error"])
    vendor=inv.get("vendor_name") or ""
    matches=[(name,fuzz.ratio(vendor.lower(),name.lower())) for name in VENDORS]
    exact_gstin=next((n for n,v in VENDORS.items() if inv.get("gstin") and inv["gstin"]==v["gstin"]),None)
    best=max(matches,key=lambda x:x[1]) if matches else ("",0)
    resolved=exact_gstin or (best[0] if best[1]>=90 else None)
    score=100 if exact_gstin else best[1]
    if resolved is None or VENDORS.get(resolved,{}).get("status")!="approved":
        add("R3","REJECT",f"Vendor not approved or not confidently matched (name score {score:.0f}).")
    elif score<90: add("R3","REVIEW",f"Vendor name match is ambiguous (score {score:.0f}).")
    else: add("R3","APPROVE",f"Vendor matched to {resolved} (score {score:.0f}).")
    if resolved and inv.get("bank_account") and inv["bank_account"] != VENDORS[resolved]["bank"]:
        add("R4","REVIEW","Bank account differs from vendor master. Confirm payment details by phone.")
    elif resolved: add("R4","APPROVE","Bank account matches vendor master.")
    # duplicates
    for old in history:
        if old.get("hash") and inv.get("file_hash")==old["hash"]:
            add("R5","REJECT","Exact file has already been processed."); break
        if old.get("vendor")==resolved and norm_invoice(old.get("invoice_no"))==norm_invoice(inv.get("invoice_number")) and inv.get("invoice_number"):
            add("R5","REJECT","Duplicate invoice number after punctuation/zero normalisation."); break
    if not any(f["rule"]=="R5" for f in findings):
        add("R5","APPROVE","No matching file or normalised invoice number found.")
    for old in history:
        if old.get("vendor")==resolved and old.get("total") and total and old.get("po") != inv.get("po_number") and abs(float(old["total"])-float(total))<=1:
            try:
                if abs((date.fromisoformat(inv["invoice_date"])-date.fromisoformat(old["date"])).days)<=7 and norm_invoice(old.get("invoice_no"))!=norm_invoice(inv.get("invoice_number")):
                    add("R6","REVIEW","Same vendor and amount within 7 days under a different invoice number."); break
            except: pass
    po_ref=inv.get("po_number")
    po=next((p for p in POS if p["po"]==po_ref),None)
    if po_ref:
        if not po: add("R7","HOLD",f"PO {po_ref} was not found.")
        elif po["vendor"]!=resolved or po["status"]!="open": add("R7","REVIEW","PO is closed or belongs to a different vendor.")
        else: add("R7","APPROVE",f"PO {po_ref} belongs to the vendor and is open.")
    else:
        candidates=[]
        for p in POS:
            used=approved_totals.get(p["po"],0)
            tol=min(p["amount"]*.02,5000)
            if p["vendor"]==resolved and p["status"]=="open" and inv.get("subtotal") and abs((p["amount"]-used)-float(inv["subtotal"]))<=tol:
                candidates.append(p)
        if len(candidates)==1:
            po=candidates[0]; add("R8","REVIEW",f"No PO reference. Suggested {po['po']} based on vendor and amount.")
        else: add("R8","HOLD","No PO reference and matching PO is not unique.")
    if po:
        if inv.get("currency","INR")!=po["currency"]: add("R9","REVIEW","Invoice currency differs from PO currency.")
        else: add("R9","APPROVE","Currency matches PO.")
        used=approved_totals.get(po["po"],0)
        balance=po["amount"]-used
        tol=min(po["amount"]*.02,5000)
        amount=float(inv.get("subtotal") or 0)
        if amount>balance+tol: add("R10","REVIEW",f"Pre-tax amount exceeds remaining PO balance by ₹{amount-balance:,.0f}.")
        else: add("R10","APPROVE",f"Within PO balance. Remaining before this invoice: ₹{balance:,.0f}.")
    else:
        if not po_ref: pass
    if inv.get("pre_tax_derived"): add("R10","REVIEW","Pre-tax amount was derived using assumed 18% GST; manual verification required.")
    decision=max((f["status"] for f in findings),key=lambda x:SEVERITY[x],default="REVIEW")
    return decision, findings, resolved, po
