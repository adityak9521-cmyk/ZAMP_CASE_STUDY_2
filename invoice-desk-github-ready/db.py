import sqlite3, json, os
DB=os.getenv("INVOICE_DB","invoice_desk.db")
def conn():
 c=sqlite3.connect(DB,check_same_thread=False); c.row_factory=sqlite3.Row; return c
def init():
 c=conn(); c.execute("""create table if not exists runs(id integer primary key autoincrement, created text, filename text, decision text, vendor text, invoice_no text, total real, po text, extracted text, findings text, source text, reviewed text default '')"""); c.commit(); c.close()
def save(row):
 c=conn(); c.execute("insert into runs(created,filename,decision,vendor,invoice_no,total,po,extracted,findings,source) values(datetime('now'),?,?,?,?,?,?,?,?,?)",(row["filename"],row["decision"],row.get("vendor"),row.get("invoice_no"),row.get("total"),row.get("po"),json.dumps(row["extracted"]),json.dumps(row["findings"]),row["source"])); c.commit(); c.close()
def all_runs():
 c=conn(); rows=[dict(x) for x in c.execute("select * from runs order by id desc")]; c.close(); return rows
def review(run_id, action, note):
 c=conn(); c.execute("update runs set reviewed=? where id=?", (action+" — "+note,run_id)); c.commit(); c.close()
def reset():
 c=conn(); c.execute("delete from runs"); c.commit(); c.close()
