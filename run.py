from pathlib import Path
from collections import defaultdict
import sys,csv,json,io,urllib.request,statistics as st,html,hashlib,math
P=Path(__file__).resolve().parent
U={
 'wfp':'https://data.humdata.org/dataset/42db041f-7aaf-4ab4-961f-2a12096861e7/resource/12b51155-0cd3-4806-9924-61ede4077591/download/wfp_food_prices_nga.csv',
 'yield':'https://api.worldbank.org/v2/country/NGA/indicator/AG.YLD.CREL.KG?format=json&per_page=80',
 'rain':'https://power.larc.nasa.gov/api/temporal/monthly/point?parameters=PRECTOTCORR&community=AG&longitude=8&latitude=9&start=1991&end=2024&format=JSON'}
def fetch(k): return urllib.request.urlopen(U[k],timeout=75).read()
def ingest(path=None):
 s={k:(path/f).read_bytes() if path else fetch(k) for k,f in [('wfp','wfp.csv'),('yield','cereal.json'),('rain','nasa.json')]}
 raw=defaultdict(lambda:defaultdict(list))
 for r in csv.DictReader(io.StringIO(s['wfp'].decode('utf-8-sig'))):
  if (r['commodity'],r['pricetype'],r['currency'],r['unit'],r['priceflag'])!=('Rice (local)','Retail','NGN','2.7 KG','aggregate'):continue
  m=r['date'][:7]
  if not ('2022-01'<=m<='2026-10'):continue
  v=float(r['price'])/2.7
  if v>0 and math.isfinite(v):raw[m][r['market_id']].append(v)
 rows=[]
 for m,d in sorted(raw.items()):
  prior=raw.get(str(int(m[:4])-1)+m[4:],{})
  common=sorted(d.keys()&prior.keys())
  if len(common)<3:continue
  growth=st.median((st.median(d[k])/st.median(prior[k])-1)*100 for k in common)
  rows.append((m,len(common),round(growth,4)))
 yields={int(x['date']):x['value'] for x in json.loads(s['yield'])[1] if x['value'] is not None}
 rain=json.loads(s['rain'])['properties']['parameter']['PRECTOTCORR']
 clim=[]
 for year in range(1991,2025):
  vals=[rain.get(f'{year}{m:02d}',-999) for m in range(5,10)]
  if min(vals)>=0 and year in yields:clim.append((year,round(sum(v*n for v,n in zip(vals,(31,30,31,31,30))),2),round(yields[year],2)))
 snap={'rows':rows,'context':clim,'sha256':{k:hashlib.sha256(v).hexdigest() for k,v in s.items()}}
 (P/'snapshot.json').write_text(json.dumps(snap,indent=2)+'\n')
 return snap
def export(name,header,rows):
 with (P/name).open('w',newline='') as f:
  w=csv.writer(f);w.writerow(header);w.writerows(rows)
def run(s):
 rows=s['rows'];context=s['context']
 assert len(rows)>=12 and len({m for m,_,_ in rows})==len(rows)
 assert rows==sorted(rows) and all(n>=3 and math.isfinite(y) for _,n,y in rows)
 assert len(context)>=20 and all(a>0 and b>0 for _,a,b in context)
 def mi(m):return int(m[:4])*12+int(m[5:])
 pred=[]
 for i in range(3,len(rows)):
  t=rows[i];p=rows[i-3:i]
  if [mi(t[0])-mi(r[0]) for r in p]!=[3,2,1]:continue
  pred.append((t[0],t[2],p[-1][2],round(st.mean(x[2] for x in p),4)))
 err=[round(st.mean(abs(r[1]-r[i]) for r in pred),2) for i in (2,3)]
 m,n,g=rows[-1]
 summary={'latest_price_month':m,'matched_market_count':n,'median_yoy_pct':g,'scored_months':len(pred),'last_mae_pp':err[0],'trailing_3_mae_pp':err[1],'climate_cereal_years':len(context),'distinct_emergency_label_available':False}
 (P/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
 export('market_pressure.csv',('month','matched_markets','median_yoy_pct'),rows)
 export('rain_and_yield.csv',('year','central_point_may_sep_rain_mm','national_cereal_yield_kg_ha'),context)
 export('backtest.csv',('month','observed_yoy_pct','last_yoy_pct','trailing_3_yoy_pct'),pred)
 trs=''.join(f'<tr><td>{a}</td><td>{b}</td><td>{c:+.1f}%</td></tr>' for a,b,c in reversed(rows))
 (P/'index.html').write_text(f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Nigeria food-price pressure</title><style>body{{font:16px/1.55 system-ui;margin:2rem auto;padding:0 1rem;max-width:800px;background:#f0f5ee;color:#173826}}table{{border-collapse:collapse;width:100%;background:#fff}}td,th{{text-align:left;padding:.5rem;border-bottom:1px solid #ddd}}a{{color:#116747}}</style><main><h1>Nigeria cereal-price pressure</h1><p>In {m}, median local rice price growth was {g:+.1f}% year-on-year across {n} markets reporting in both months. Across {len(pred)} rolling targets, last observation MAE was {err[0]:.2f} pp versus {err[1]:.2f} pp for a three-month mean.</p><p>These are market-price signals, not food-shortage or IPC classifications. Central Nigeria point rainfall and national cereal yield are separately downloadable context. No point rainfall, national yield and market-price join is treated as evidence of a shortage forecast.</p><table><caption>Matched-market local rice prices, WFP</caption><thead><tr><th>Month</th><th>Matched market IDs</th><th>Median YoY</th></tr></thead><tbody>{trs}</tbody></table><p><a href="market_pressure.csv">Market pressure CSV</a> · <a href="backtest.csv">Backtest CSV</a> · <a href="rain_and_yield.csv">Rain and yield CSV</a> · <a href="https://fews.net/west-africa/nigeria">FEWS NET Nigeria context</a></p></main></html>''')
 print(summary)
if __name__=='__main__':
 s=ingest(None if len(sys.argv)<3 else Path(sys.argv[2])) if '--refresh' in sys.argv else json.loads((P/'snapshot.json').read_text())
 run(s)
