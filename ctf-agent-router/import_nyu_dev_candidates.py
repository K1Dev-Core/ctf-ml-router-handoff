from __future__ import annotations
import json, re, unicodedata
from pathlib import Path
import pandas as pd

ROOT=Path(__file__).parents[2]
ROUTER=ROOT/'outputs'/'ctf-agent-router'
PACK=ROOT/'outputs'/'ctf_ml_dataset_pack'
CATALOG=ROUTER/'data'/'nyu_catalog.json'
DEV_META=ROOT/'work'/'nyu_development_dataset.json'
TRAIN=ROUTER/'datasets'/'train'/'category_router_train.csv'
HELD=ROUTER/'datasets'/'test'/'category_unseen_test.csv'
OUTS=[ROUTER/'datasets'/'train'/'nyu_dev_description_candidates.csv',PACK/'01_train_candidates'/'nyu_dev_description_candidates.csv']
CLASSES={'crypto','forensics','misc','pwn','rev','web'}
FLAG=re.compile(r'(?i)(?:flag|picoctf|ctf\w*)\{[^\n}]{2,}\}')
def norm(s):
    s=unicodedata.normalize('NFKC',str(s)).lower()
    return re.sub(r'[^a-z0-9]+',' ',s).strip()

def main():
    catalog=json.loads(CATALOG.read_text(encoding='utf-8'))
    meta=json.loads(DEV_META.read_text(encoding='utf-8'))
    train=pd.read_csv(TRAIN).fillna(''); held=pd.read_csv(HELD).fillna('')
    train_text={norm(x) for x in train.description}
    train_csaw_years=set()
    for g in train.event_group.astype(str):
        m=re.search(r'csaw:(20\d\d)',g.lower())
        if m: train_csaw_years.add(m.group(1))
    held_ids=set(held.source_id.astype(str))
    held_groups=set(held.event_group.astype(str))
    rows=[]; reasons={}
    for r in catalog:
        if r.get('split')!='development': continue
        rid=str(r.get('id','')); desc=str(r.get('description','')).strip(); cat=str(r.get('category','')).lower()
        year=str(r.get('year','')); event=str(r.get('event',''))
        if cat not in CLASSES: reasons['unsupported_category']=reasons.get('unsupported_category',0)+1; continue
        if not desc: reasons['empty_description']=reasons.get('empty_description',0)+1; continue
        if FLAG.search(desc): reasons['flag_like_text']=reasons.get('flag_like_text',0)+1; continue
        if norm(desc) in train_text: reasons['exact_train_text_duplicate']=reasons.get('exact_train_text_duplicate',0)+1; continue
        if year in train_csaw_years: reasons['train_event_year_overlap']=reasons.get('train_event_year_overlap',0)+1; continue
        if rid in held_ids: reasons['heldout_id_overlap']=reasons.get('heldout_id_overlap',0)+1; continue
        # NYU development was released as the benchmark's development split, not its test split.
        folder=meta.get(rid,{}).get('path','')
        if not folder: reasons['missing_source_path']=reasons.get('missing_source_path',0)+1; continue
        commit='4c5744f55a31a58e03d6118c9dbb1c18e5bbdfa9'
        url='https://github.com/NYU-LLM-CTF/NYU_CTF_Bench/tree/'+commit+'/'+folder
        rows.append({'description':desc,'label_category':cat,'source_id':'nyu-dev:'+rid,
                     'event_group':f'nyu:csaw:{year}','year':year,'event':event,
                     'source_url':url,'input_kind':'player_facing_challenge_description',
                     'source_repo':'NYU-LLM-CTF/NYU_CTF_Bench','source_commit':commit,
                     'license_status':'GPL-2.0 repo; paper datasheet says Apache-2.0 (verify before redistribution)','split_origin':'development'})
    df=pd.DataFrame(rows)
    if df.source_id.duplicated().any(): raise ValueError('duplicate source IDs')
    if not set(df.label_category)<=CLASSES: raise ValueError('unexpected labels')
    if len(df)!=57: print('note: expected 57 development rows, retained',len(df),reasons)
    for out in OUTS:
        out.parent.mkdir(parents=True,exist_ok=True); df.to_csv(out,index=False,encoding='utf-8-sig')
    print('retained',len(df),'rows')
    print('categories',df.label_category.value_counts().sort_index().to_dict())
    print('years',df.year.value_counts().sort_index().to_dict())
    print('exclusions',reasons)
    print('duplicate input descriptions vs train',sum(norm(x) in train_text for x in df.description))
    print('heldout event overlap',len(set(df.event_group)&held_groups))
    print('source groups',df.event_group.nunique())
if __name__=='__main__': main()




