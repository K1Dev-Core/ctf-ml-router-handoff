from pathlib import Path
import sys,csv,json,joblib,pandas as pd
ROOT=Path(__file__).parent
sys.path.insert(0,str(ROOT))
from predict_tool_router import rank
package=joblib.load(ROOT/'models'/'tool_router.joblib')
inputs=pd.read_csv(ROOT/'data'/'mix02_challenges_input.csv',encoding='utf-8-sig')
gold=pd.read_csv(ROOT/'data'/'mix02_tool_ground_truth.csv',encoding='utf-8-sig')
rows=[]
for _,r in inputs.iterrows():
 pred=rank(package,{'description':r.model_input},top_k=3)
 rec=pred['recommendations']; target=gold.loc[gold.case.astype(str)==str(r.case),'gold_primary_tool_family'].iloc[0]
 pred_fams=[x['tool_family'] for x in rec]
 rank_target=pred_fams.index(target)+1 if target in pred_fams else None
 rows.append({'case':r.case,'challenge':r.challenge,'model_version':pred['model_version'],'mode':pred['mode'],'category_used':pred['category_used'],
              'gold_primary_tool_family':target,'gold_family_in_model':target in package['families'],
              'rank1_family':rec[0]['tool_family'],'rank1_score':rec[0]['ranking_score'],
              'rank2_family':rec[1]['tool_family'],'rank2_score':rec[1]['ranking_score'],
              'rank3_family':rec[2]['tool_family'],'rank3_score':rec[2]['ranking_score'],
              'gold_rank_in_top3':rank_target if rank_target else 'not_in_top3_or_model'})
out=ROOT/'data'/'mix02_tool_predictions_v0_4.csv'
pd.DataFrame(rows).to_csv(out,index=False,encoding='utf-8-sig')
# Key metrics against reviewer primary-family labels; targets outside the model's six families count as misses.
print('version',package['model_version'],'alpha',package['hybrid_alpha'],'family_vocab',package['families'])
print('top1',sum(x['rank1_family']==x['gold_primary_tool_family'] for x in rows),'/18')
print('hit3',sum(x['gold_primary_tool_family'] in [x['rank1_family'],x['rank2_family'],x['rank3_family']] for x in rows),'/18')
print('unsupported gold families',sum(not x['gold_family_in_model'] for x in rows))
for x in rows:print(x['case'],x['challenge'],x['category_used'],x['rank1_family'],x['rank2_family'],x['rank3_family'],'gold='+x['gold_primary_tool_family'])
