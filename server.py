"""Zomato-style multi-region restaurant sales analytics API (SQLite, stdlib only)."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
import json, sqlite3, os, csv, io, random, mimetypes
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).parent
DB_PATH = os.getenv('DATABASE_PATH', str(ROOT / 'data' / 'sales.db'))
Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
CITIES = [
 ('Delhi','North','Delhi'),('Mumbai','West','Maharashtra'),('Bengaluru','South','Karnataka'),('Hyderabad','South','Telangana'),('Chennai','South','Tamil Nadu'),('Kolkata','East','West Bengal'),('Pune','West','Maharashtra'),('Jaipur','North','Rajasthan'),('Lucknow','North','Uttar Pradesh'),('Ahmedabad','West','Gujarat'),('Kochi','South','Kerala'),('Bhopal','Central','Madhya Pradesh')]
CUISINES=['North Indian','Biryani','Chinese','South Indian','Pizza','Desserts','Fast Food','Mughlai','Cafe','Healthy']

def connect():
    db=sqlite3.connect(DB_PATH, timeout=15); db.row_factory=sqlite3.Row
    db.execute('PRAGMA journal_mode=WAL'); db.execute('PRAGMA foreign_keys=ON'); return db

def init_db():
    with connect() as db:
        db.execute('''CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY, order_date TEXT NOT NULL, city TEXT NOT NULL, region TEXT NOT NULL, state TEXT NOT NULL, restaurant TEXT NOT NULL, cuisine TEXT NOT NULL, order_value REAL NOT NULL, discount REAL DEFAULT 0, delivery_fee REAL DEFAULT 0, rating REAL, status TEXT DEFAULT 'Delivered', channel TEXT DEFAULT 'App')''')
        db.execute('CREATE INDEX IF NOT EXISTS idx_orders_date ON orders(order_date)')
        db.execute('CREATE INDEX IF NOT EXISTS idx_orders_geo ON orders(city, region)')
        if db.execute('SELECT COUNT(*) FROM orders').fetchone()[0] == 0: seed(db)

def seed(db):
    random.seed(41); names=['Spice Route','The Biryani House','Urban Tadka','Dosa District','Wok This Way','Curry Leaf','Little Italy','Sweet Truth','Green Bowl','Royal Kitchen','Burger Junction','Cafe Mocha']
    start=date.today()-timedelta(days=179); batch=[]
    for n in range(5600):
        city,region,state=random.choice(CITIES); dt=start+timedelta(days=random.randrange(180)); cuisine=random.choice(CUISINES)
        base=random.choice([220,280,340,420,520,680,850]); value=max(100,base+random.gauss(0,base*.22)); disc=random.choice([0,0,0,10,15,20,25]); rating=round(min(5,max(2.8,random.gauss(4.15,.48))),1)
        batch.append((dt.isoformat(),city,region,state,random.choice(names),cuisine,round(value,2),disc,random.choice([0,0,15,25,35]),rating,random.choices(['Delivered','Cancelled','Refunded'],[.94,.04,.02])[0],random.choice(['App','Web','App','App'])))
    db.executemany('INSERT INTO orders(order_date,city,region,state,restaurant,cuisine,order_value,discount,delivery_fee,rating,status,channel) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',batch)

def filters(q):
    where=[]; args=[]
    for key,col in [('city','city'),('region','region'),('cuisine','cuisine')]:
        if q.get(key) and q[key][0]!='All': where.append(col+'=?'); args.append(q[key][0])
    if q.get('from'): where.append('order_date>=?'); args.append(q['from'][0])
    if q.get('to'): where.append('order_date<=?'); args.append(q['to'][0])
    return (' WHERE '+' AND '.join(where) if where else ''),args

def query_data(q):
    where,args=filters(q)
    with connect() as db:
        total=db.execute(f'''SELECT COUNT(*) orders, SUM(CASE WHEN status='Delivered' THEN order_value-discount+delivery_fee ELSE 0 END) revenue, AVG(CASE WHEN status='Delivered' THEN rating END) rating, SUM(CASE WHEN status='Delivered' THEN 1 ELSE 0 END) delivered, SUM(discount) discount FROM orders{where}''',args).fetchone()
        byday=db.execute(f"SELECT substr(order_date,1,10) day, SUM(CASE WHEN status='Delivered' THEN order_value-discount+delivery_fee ELSE 0 END) revenue, SUM(CASE WHEN status='Delivered' THEN 1 ELSE 0 END) orders FROM orders{where} GROUP BY day ORDER BY day",args).fetchall()
        cities=db.execute(f"SELECT city,region,COUNT(*) orders,SUM(CASE WHEN status='Delivered' THEN order_value-discount+delivery_fee ELSE 0 END) revenue,AVG(rating) rating FROM orders{where} GROUP BY city ORDER BY revenue DESC LIMIT 10",args).fetchall()
        cuisines=db.execute(f"SELECT cuisine,COUNT(*) orders,SUM(CASE WHEN status='Delivered' THEN order_value-discount+delivery_fee ELSE 0 END) revenue FROM orders{where} GROUP BY cuisine ORDER BY revenue DESC",args).fetchall()
        restaurants=db.execute(f"SELECT restaurant,city,cuisine,COUNT(*) orders,SUM(CASE WHEN status='Delivered' THEN order_value-discount+delivery_fee ELSE 0 END) revenue,AVG(rating) rating FROM orders{where} GROUP BY restaurant,city ORDER BY revenue DESC LIMIT 8",args).fetchall()
        opts={k:[r[0] for r in db.execute(f'SELECT DISTINCT {k} FROM orders ORDER BY {k}')] for k in ['city','region','cuisine']}
    return {'kpis':{'revenue':round(total['revenue'] or 0,2),'orders':total['delivered'] or 0,'avgOrderValue':round((total['revenue'] or 0)/(total['delivered'] or 1),2),'rating':round(total['rating'] or 0,2),'discount':round(total['discount'] or 0,2),'totalOrders':total['orders'] or 0},'timeline':[dict(r) for r in byday],'cities':[dict(r) for r in cities],'cuisines':[dict(r) for r in cuisines],'restaurants':[dict(r) for r in restaurants],'options':opts}

class Handler(BaseHTTPRequestHandler):
    def send_json(self,data,status=200):
        body=json.dumps(data).encode(); self.send_response(status); self.send_header('Content-Type','application/json'); self.send_header('Content-Length',str(len(body))); self.send_header('Access-Control-Allow-Origin','*'); self.send_header('Access-Control-Allow-Headers','Content-Type'); self.send_header('Access-Control-Allow-Methods','GET,POST,OPTIONS'); self.end_headers(); self.wfile.write(body)
    def do_OPTIONS(self): self.send_json({})
    def do_GET(self):
        parsed=urlparse(self.path); q=parse_qs(parsed.query)
        if parsed.path=='/api/health': return self.send_json({'ok':True,'database':'sqlite','regions':len(CITIES)})
        if not parsed.path.startswith('/api/'):
            target = ROOT / ('index.html' if parsed.path == '/' else parsed.path.lstrip('/'))
            if target.is_file() and target.parent == ROOT:
                body=target.read_bytes(); self.send_response(200); self.send_header('Content-Type',mimetypes.guess_type(str(target))[0] or 'application/octet-stream'); self.send_header('Content-Length',str(len(body))); self.end_headers(); self.wfile.write(body); return
            return self.send_json({'error':'Not found'},404)
        if parsed.path=='/api/dashboard': return self.send_json(query_data(q))
        if parsed.path=='/api/orders':
            where,args=filters(q); limit=min(int(q.get('limit',['100'])[0]),500); offset=int(q.get('offset',['0'])[0])
            with connect() as db:
                rows=db.execute(f'SELECT * FROM orders{where} ORDER BY order_date DESC LIMIT ? OFFSET ?',args+[limit,offset]).fetchall()
                count=db.execute(f'SELECT COUNT(*) FROM orders{where}',args).fetchone()[0]
            return self.send_json({'items':[dict(r) for r in rows],'total':count,'limit':limit,'offset':offset})
        if parsed.path=='/api/export':
            where,args=filters(q)
            with connect() as db: rows=db.execute(f'SELECT * FROM orders{where} ORDER BY order_date DESC',args).fetchall()
            output=io.StringIO(); writer=csv.writer(output); writer.writerow(rows[0].keys() if rows else ['id','order_date','city','region','state','restaurant','cuisine','order_value','discount','delivery_fee','rating','status','channel']); writer.writerows([tuple(r) for r in rows])
            body=output.getvalue().encode(); self.send_response(200); self.send_header('Content-Type','text/csv'); self.send_header('Content-Disposition','attachment; filename="sales-export.csv"'); self.send_header('Content-Length',str(len(body))); self.end_headers(); self.wfile.write(body); return
        return self.send_json({'error':'Not found'},404)
    def do_POST(self):
        if urlparse(self.path).path!='/api/orders/import': return self.send_json({'error':'Not found'},404)
        try:
            length=int(self.headers.get('Content-Length',0)); raw=self.rfile.read(length).decode('utf-8-sig'); reader=csv.DictReader(io.StringIO(raw)); required={'order_date','city','region','state','restaurant','cuisine','order_value'}
            if not reader.fieldnames or not required.issubset(set(reader.fieldnames)): return self.send_json({'error':'CSV needs columns: '+', '.join(sorted(required))},400)
            rows=[]
            for row in reader:
                city=row['city']; known=next((x for x in CITIES if x[0].lower()==city.lower()),None); region=row.get('region') or (known[1] if known else 'Other'); state=row.get('state') or (known[2] if known else 'Other')
                rows.append((row['order_date'],city,region,state,row['restaurant'],row['cuisine'],float(row['order_value']),float(row.get('discount') or 0),float(row.get('delivery_fee') or 0),float(row.get('rating') or 0) or None,row.get('status') or 'Delivered',row.get('channel') or 'App'))
            with connect() as db: db.executemany('INSERT INTO orders(order_date,city,region,state,restaurant,cuisine,order_value,discount,delivery_fee,rating,status,channel) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',rows)
            return self.send_json({'imported':len(rows)},201)
        except Exception as e: return self.send_json({'error':str(e)},400)
    def log_message(self,*args): pass

if __name__=='__main__':
    init_db(); host=os.getenv('HOST','0.0.0.0'); port=int(os.getenv('PORT','8000')); print(f'Dashboard API listening on {host}:{port} · database={DB_PATH}',flush=True); ThreadingHTTPServer((host,port),Handler).serve_forever()
