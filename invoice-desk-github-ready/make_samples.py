from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.lib.units import mm
import os
os.makedirs("samples",exist_ok=True)
data=[
("01_happy","Apex Industrial","27AABCA1234F1Z5","APX-101","2026-12-01","PO-1001",100000,18000,118000,"000123456789"),
("02_duplicate_scan","Apex Industrial","27AABCA1234F1Z5","APX/0101","2026-12-02","PO-1001",100000,18000,118000,"000123456789"),
("03_split_a","BlueLine Logistics","27BBBLB2345G1Z6","BL-01","2026-12-03","PO-1002",120000,21600,141600,"000987654321"),
("04_split_b","BlueLine Logistics","27BBBLB2345G1Z6","BL-02","2026-12-04","PO-1002",120000,21600,141600,"000987654321"),
("05_split_c","BlueLine Logistics","27BBBLB2345G1Z6","BL-03","2026-12-05","PO-1002",90000,16200,106200,"000987654321"),
("06_bank_change","Crestview IT","27CCCCC3456H1Z7","CV-55","2026-12-06","PO-1003",75000,13500,88500,"009999999999"),
("07_scan_no_po","Apex Industrial","27AABCA1234F1Z5","APX-117","2026-12-07","",42000,7560,49560,"000123456789")]
for slug,v,g,i,d,p,s,t,total,b in data:
 c=canvas.Canvas(f"samples/{slug}.pdf",pagesize=A4); y=790
 c.setFont("Helvetica-Bold",20); c.drawString(55,y,"TAX INVOICE"); y-=42
 c.setFont("Helvetica",11)
 for line in [f"Vendor: {v}",f"GSTIN: {g}",f"Invoice No: {i}",f"Date: {d}",f"PO Reference: {p or 'Not provided'}",f"Bank Account: {b}","",f"Subtotal: ₹{s:,.2f}",f"GST: ₹{t:,.2f}",f"Total: ₹{total:,.2f}"]:
  c.drawString(55,y,line); y-=25
 c.drawString(55,350,"Demo document — fictitious vendor and payment details.")
 c.save()
