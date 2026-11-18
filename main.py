import os, json, sqlite3, uuid, re, datetime
from pathlib import Path
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
load_dotenv()
BASE=Path(__file__).parent; DB=BASE/"opspilot.db"
app=FastAPI(title="OpsPilot API")
app.mount("/static",StaticFiles(directory=BASE/"static"),name="static")
def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
def db():
 c=sqlite3.connect(DB); c.row_factory=sqlite3.Row; return c
with db() as c:
 c.execute("CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY, amount REAL, within_window INTEGER, customer TEXT)")
 c.execute("CREATE TABLE IF NOT EXISTS workflows(id TEXT PRIMARY KEY, request TEXT, status TEXT, risk TEXT, order_id TEXT, amount REAL, trace TEXT, report TEXT, created_at TEXT)")
 if c.execute("SELECT COUNT(*) FROM orders").fetchone()[0]==0:
  c.executemany("INSERT INTO orders VALUES(?,?,?,?)",[("1042",7500,1,"Arun"),("1008",2000,1,"Priya"),("1055",4200,1,"Kavin"),("1099",1200,0,"Meena")])
class Run(BaseModel):
 request:str=Field(min_length=4,max_length=1500)
class Decision(BaseModel): decision:str
def event(stage,message,level="info"): return {"time":now(),"stage":stage,"message":message,"level":level}
def gemini_plan(text):
 key=os.getenv("GEMINI_API_KEY")
 if not key:return None,"Gemini not configured; deterministic demo routing used."
 try:
  from google import genai
  client=genai.Client(api_key=key)
  prompt='Return only JSON keys summary (string), order_id (string or null), proposed_steps (array of strings). Plan this business request, but do not approve actions; application code enforces policy. Request: '+text
  r=client.models.generate_content(model=os.getenv("GEMINI_MODEL","gemini-flash-latest"),contents=prompt,config={"response_mime_type":"application/json","temperature":0.1})
  return json.loads(r.text),None
 except Exception as e:return None,"Gemini unavailable ("+type(e).__name__+"); demo routing used."
@app.get("/")
def home():return FileResponse(BASE/"static/index.html")
@app.get("/api/health")
def health():return {"ok":True,"gemini_configured":bool(os.getenv("GEMINI_API_KEY")),"model":os.getenv("GEMINI_MODEL","gemini-flash-latest")}
@app.get("/api/metrics")
def metrics():
 with db() as c:
  return {"workflows":c.execute("SELECT COUNT(*) FROM workflows").fetchone()[0],"completed":c.execute("SELECT COUNT(*) FROM workflows WHERE status='completed'").fetchone()[0],"pending":c.execute("SELECT COUNT(*) FROM workflows WHERE status='pending_approval'").fetchone()[0],"gemini_configured":bool(os.getenv("GEMINI_API_KEY"))}
@app.get("/api/workflows")
def history():
 with db() as c: rows=c.execute("SELECT * FROM workflows ORDER BY created_at DESC LIMIT 50").fetchall()
 return [dict(r)|{"trace":json.loads(r["trace"]),"report":json.loads(r["report"])} for r in rows]
@app.post("/api/run")
def run(body:Run):
 text=body.request.strip(); plan,warning=gemini_plan(text)
 m=re.search(r"order\s*#?\s*(\d{3,})",text,re.I); oid=(plan or {}).get("order_id") or (m.group(1) if m else ("1042" if "refund" in text.lower() else None))
 trace=[event("REQUEST",text)]
 if plan:
  trace.append(event("GEMINI_PLAN",plan.get("summary","Gemini created a plan.")))
  for s in plan.get("proposed_steps",[])[:5]:trace.append(event("PLAN",str(s)))
 else:trace.extend([event("PLANNER",warning,"warning"),event("PLAN","Lookup order → check policy → evaluate risk → notification → report")])
 if "tool failure" in text.lower() or "retry test" in text.lower():trace.extend([event("TOOL","Simulated first lookup failure.","warning"),event("RETRY","Retrying lookup against SQLite sample data.","warning")])
 with db() as c: row=c.execute("SELECT * FROM orders WHERE id=?",(str(oid),)).fetchone() if oid else None
 amount=0; risk="unknown"; status="failed"
 if not row:trace.append(event("DATABASE_LOOKUP","No sample order found. Try #1008, #1042, #1055, or #1099.","error"))
 else:
  amount=float(row["amount"]);trace.append(event("DATABASE_LOOKUP",f"Order #{oid} found · ₹{amount:,.2f} · customer {row['customer']}","success"))
  if not row["within_window"]:
   status="blocked";risk="high";trace.extend([event("POLICY_CHECK","Outside configured refund window.","error"),event("SAFETY","Blocked by policy; approval cannot override this policy failure.","error")])
  elif amount>5000:
   status="pending_approval";risk="high";trace.extend([event("POLICY_CHECK","Refund window check passed.","success"),event("RISK_CHECK",f"₹{amount:,.2f} exceeds demo ₹5,000 threshold.","warning"),event("HOLD","Paused until manager approval.","warning")])
  else:
   status="completed";risk="low";trace.extend([event("POLICY_CHECK","Refund window check passed.","success"),event("RISK_CHECK",f"₹{amount:,.2f} is below demo ₹5,000 threshold.","success"),event("NOTIFICATION","Customer notification simulated; no real message sent.","success"),event("REPORT","Report generated and saved.","success")])
 wid=str(uuid.uuid4())[:8]; report={"workflow_id":wid,"request":text,"order_id":oid,"amount":amount,"status":status,"risk":risk,"notification":"simulated only","summary":{"completed":"Workflow completed (simulation)","pending_approval":"Waiting for manager approval","blocked":"Blocked by policy","failed":"Could not find matching order"}.get(status),"created_at":now()}
 with db() as c:c.execute("INSERT INTO workflows VALUES(?,?,?,?,?,?,?,?,?)",(wid,text,status,risk,oid,amount,json.dumps(trace),json.dumps(report),now()))
 return {"id":wid,"status":status,"risk":risk,"trace":trace,"report":report,"gemini_used":bool(plan),"planner_warning":warning}
@app.post("/api/workflows/{wid}/decision")
def decision(wid:str,body:Decision):
 if body.decision not in ("approve","reject"):raise HTTPException(400,"Decision must be approve or reject")
 with db() as c:
  row=c.execute("SELECT * FROM workflows WHERE id=?",(wid,)).fetchone()
  if not row:raise HTTPException(404,"Workflow not found")
  if row["status"]!="pending_approval":raise HTTPException(409,"Workflow is not awaiting approval")
  trace=json.loads(row["trace"]);status="completed" if body.decision=="approve" else "rejected"
  trace.append(event("HUMAN_APPROVAL" if body.decision=="approve" else "HUMAN_REJECTION","Demo approval recorded; notification remains simulated." if body.decision=="approve" else "Rejected; no refund action executed.","success" if status=="completed" else "error"))
  if status=="completed":trace.extend([event("NOTIFICATION","Customer notification simulated.","success"),event("REPORT","Final report saved.","success")])
  report=json.loads(row["report"]);report.update(status=status,summary="Approved and completed (simulation)" if status=="completed" else "Rejected by manager")
  c.execute("UPDATE workflows SET status=?,trace=?,report=? WHERE id=?",(status,json.dumps(trace),json.dumps(report),wid))
 return {"id":wid,"status":status,"trace":trace,"report":report}
