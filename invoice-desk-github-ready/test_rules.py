from rules import decide
base={"vendor_name":"Apex Industrial","gstin":"27AABCA1234F1Z5","invoice_number":"APX-101","invoice_date":"2026-12-01","po_number":"PO-1001","currency":"INR","subtotal":100000,"tax":18000,"total":118000,"bank_account":"000123456789"}
def run(label, inv, expected, history=None, totals=None):
 got=decide(inv,history,totals)[0]; assert got==expected,(label,got,expected); print("ok",label,got)
run("happy",dict(base), "APPROVE", history=[])
run("duplicate",dict(base,invoice_number="APX/0101"),"REJECT")
run("bank change",dict(base,invoice_number="CV-55",vendor_name="Crestview IT",gstin="27CCCCC3456H1Z7",bank_account="999"),"REVIEW",history=[])
run("missing invoice",dict(base,invoice_number=None),"HOLD",history=[])
run("arithmetic",dict(base,total=120000),"REVIEW",history=[])
run("unknown PO",dict(base,po_number="PO-9999"),"HOLD",history=[])
run("currency",dict(base,currency="USD"),"REVIEW",history=[])
