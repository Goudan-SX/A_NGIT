# -*- coding: utf-8 -*-
"""小型评测集：运行本地规则，输出误报/漏报。"""
from __future__ import annotations
import json, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from backend.app import analyzer
rows=[json.loads(x) for x in (ROOT/'backend/data/eval_cases.jsonl').read_text(encoding='utf-8').splitlines() if x.strip()]
result={"normal":[],"scam":[],"gray":[]}
for row in rows:
    r=analyzer.analyze_text(row['text'])
    hit=int(r.get('risk_score',0))>=70
    result[row['label']].append({"id":row['id'],"score":r.get('risk_score'),"hit":hit,"type":r.get('scam_type')})
scam=result['scam']; normal=result['normal']
tp=sum(1 for x in scam if x['hit']); fn=len(scam)-tp
fp=sum(1 for x in normal if x['hit']); tn=len(normal)-fp
recall=round(tp/len(scam)*100,1) if scam else 0
precision=round(tp/(tp+fp)*100,1) if tp+fp else 0
print(json.dumps({"counts":{"scam":len(scam),"normal":len(normal),"gray":len(result['gray'])},
 "tp":tp,"fn":fn,"fp":fp,"tn":tn,"recall":recall,"precision":precision,
 "scam_misses":[x for x in scam if not x['hit']],
 "normal_false_positives":[x for x in normal if x['hit']],
 "gray":result['gray']},ensure_ascii=False,indent=2))
