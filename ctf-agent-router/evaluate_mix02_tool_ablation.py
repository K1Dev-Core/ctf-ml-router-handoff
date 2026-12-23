"""Feature and category-weight ablations on reviewer-labeled Mix-02 tool set."""
from pathlib import Path
import json
import numpy as np
import pandas as pd
from scipy.special import expit
from sklearn.pipeline import Pipeline
from sklearn.model_selection import StratifiedGroupKFold
from compare_algorithms import features,cat_estimator,tool_estimator,tool_raw_scores
ROOT=Path(__file__).parent;DATA=ROOT/'data';REPORTS=ROOT/'reports'
# Load curated evaluation labels; never used to fit the candidate rankers.
inputs=pd.read_csv(DATA/'mix02_challenges_input.csv',encoding='utf-8-sig').fillna('')
gold=pd.read_csv(DATA/'mix02_tool_ground_truth.csv',encoding='utf-8-sig').fillna('')
cat_df=pd.read_csv(DATA/'training_category.csv').fillna('')
tool_df=pd.read_csv(DATA/'training_tools_weak.csv').fillna('')
old_cat=pd.read_csv(DATA/'mix02_category_predictions.csv',encoding='utf-8-sig').fillna('')
old_tools=pd.read_csv(DATA/'mix02_tool_predictions_all_models.csv',encoding='utf-8-sig').fillna('')
categories=['crypto','forensics','misc','pwn','rev','web']
# Training tool labels and support
label_lists=tool_df.label_tool_families.map(lambda v:json.loads(v) if isinstance(v,str) and v.strip() else [])
families=sorted({z for a in label_lists for z in a})
fi={f:i for i,f in enumerate(families)}
y=np.zeros((len(tool_df),len(families)),dtype=int)
for i,labels in enumerate(label_lists):
 for label in labels:
  if label in fi:y[i,fi[label]]=1
train_cats=tool_df.visible_category.astype(str).to_numpy()
global_prior=y.mean(axis=0)
by_cat={c:y[train_cats==c].mean(axis=0) for c in set(train_cats)}
test_cat=old_cat.pred_ComplementNB.astype(str).to_numpy()
target=gold.gold_primary_tool_family.astype(str).to_numpy()

# Category model probabilities out-of-fold for tool training examples, and full-fit probabilities for test.
cat_x=cat_df.description.astype(str).to_numpy();cat_y=cat_df.label_category.astype(str).to_numpy();cat_groups=cat_df.event_group.astype(str).to_numpy();cat_ids=cat_df.source_id.to_numpy()
oof=np.zeros((len(cat_df),len(categories)))
cv=StratifiedGroupKFold(n_splits=4,shuffle=True,random_state=42)
for tr,va in cv.split(cat_x,cat_y,cat_groups):
 m=Pipeline([('features',features()),('classifier',cat_estimator('ComplementNB'))]).fit(cat_x[tr],cat_y[tr])
 pr=m.predict_proba(cat_x[va]); cls=list(m.named_steps['classifier'].classes_)
 for j,c in enumerate(cls):oof[va,categories.index(c)]=pr[:,j]
prob_by_id={int(cid):oof[i] for i,cid in enumerate(cat_ids)}
missing=[int(i) for i in tool_df.source_id if int(i) not in prob_by_id]
if missing:raise ValueError(f'missing OOF category probs: {missing[:5]}')
full_cat=Pipeline([('features',features()),('classifier',cat_estimator('ComplementNB'))]).fit(cat_x,cat_y)
test_prob=full_cat.predict_proba(inputs.model_input.astype(str).tolist()); cls=list(full_cat.named_steps['classifier'].classes_)
test_probs=np.zeros((len(inputs),len(categories)))
for j,c in enumerate(cls):test_probs[:,categories.index(c)]=test_prob[:,j]

def soft_tokens(p):
 # Coarse bins prevent treating NB probability estimates as calibrated continuous values.
 return ' '.join(f'catprob_{c}_{min(9,int(float(v)*10))}' for c,v in zip(categories,p))

def fit_ranker(xtrain):
 return Pipeline([('features',features()),('classifier',tool_estimator('OvR LogisticRegression'))]).fit(xtrain,y)

def model_scores(model,xtest):
 raw=tool_raw_scores(model,xtest)
 return np.asarray(raw) # LR predict_proba from OVR

def rank_metrics(scores):
 rows=[]
 for i,s in enumerate(scores):
  order=np.argsort(s)[::-1];rank=int(np.flatnonzero(order==fi.get(target[i],-1))[0]+1) if target[i] in fi else 999
  rows.append({'rank':rank,'top1':int(rank==1),'hit3':int(rank<=3),'mrr':(1/rank if rank<=3 else 0.0),'ndcg3':(1/np.log2(rank+1) if rank<=3 else 0.0),
               'top3':'|'.join(families[j] for j in order[:3]),'top1_family':families[order[0]],'top1_score':float(s[order[0]])})
 return rows

train_desc=tool_df.description.astype(str).to_numpy();test_desc=(inputs.challenge.astype(str)+'\n'+inputs.prompt.astype(str)).to_numpy();test_files=inputs.model_input.astype(str).to_numpy()
train_hard=np.array([f'visible_category_{c}\n{d}' for c,d in zip(train_cats,train_desc)],dtype=object)
test_hard=np.array([f'visible_category_{c}\n{d}' for c,d in zip(test_cat,test_files)],dtype=object)
train_soft=np.array([f'{d}\n{soft_tokens(prob_by_id[int(sid)])}' for d,sid in zip(train_desc,tool_df.source_id)],dtype=object)
test_soft=np.array([f'{d}\n{soft_tokens(p)}' for d,p in zip(test_files,test_probs)],dtype=object)

# Candidate conditions use the same ranker algorithm; vary category and artifact inputs/weighting.
variants=[]
# Category prior only baseline
prior_scores=np.vstack([by_cat.get(c,global_prior) for c in test_cat])
variants.append(('A category prior only',None,prior_scores))
# Text-only and text plus artifact names, no category feature or prior
m_text=fit_ranker(train_desc)
variants.append(('B description only',m_text,model_scores(m_text,test_desc.tolist())))
variants.append(('C description + artifact names (inference text)',m_text,model_scores(m_text,test_files.tolist())))
# Hard category text feature, no prior
m_hard=fit_ranker(train_hard)
hard_scores=model_scores(m_hard,test_hard.tolist())
variants.append(('D description + file names + hard category; no prior',m_hard,hard_scores))
# Same feature/model as current production; vary category-prior mix.
prior=np.vstack([by_cat.get(c,global_prior) for c in test_cat])
for alpha in (0.25,0.5,1.0,2.0,4.0):
 mix=(prior+alpha*hard_scores)/(1+alpha)
 pct=round(100/(1+alpha))
 variants.append((f'E hard category + prior (prior {pct}%)',m_hard,mix))
# Soft category probabilities generated OOF for training examples; full model probabilities for test.
m_soft=fit_ranker(train_soft)
variants.append(('F description + file names + soft category probabilities',m_soft,model_scores(m_soft,test_soft.tolist())))

prediction_rows=[];metric_rows=[]
for name,model,scores in variants:
 results=rank_metrics(scores)
 for i,res in enumerate(results):
  prediction_rows.append({'case':inputs.iloc[i]['case'],'challenge':inputs.iloc[i]['challenge'],'predicted_category':test_cat[i],
                          'tool_variant':name,'gold_primary_tool_family':target[i],'gold_family_supported':target[i] in fi,
                          'predicted_top1_family':res['top1_family'],'rank1_score':round(res['top1_score'],6),
                          'top3_families':res['top3'],'gold_rank':res['rank'] if res['rank']<999 else 'not_in_model_classes',
                          'top1_correct':res['top1'],'hit_at_3':res['hit3']})
 n=len(results);supported=sum(r['gold_family_supported'] for r in prediction_rows[-n:])
 metric_rows.append({'variant':name,'top1_accuracy':float(np.mean([r['top1'] for r in results])),
                     'hit_at_3':float(np.mean([r['hit3'] for r in results])),
                     'mrr_at_3':float(np.mean([r['mrr'] for r in results])),
                     'ndcg_at_3':float(np.mean([r['ndcg3'] for r in results])),
                     'gold_targets_supported':supported,'n_test':n,
                     'hit_at_3_given_supported':float(np.mean([r['hit3'] for r,pr in zip(results,prediction_rows[-n:]) if pr['gold_family_supported']]))})

pred_df=pd.DataFrame(prediction_rows);metrics=pd.DataFrame(metric_rows)
pred_df.to_csv(DATA/'mix02_tool_ablation_predictions.csv',index=False,encoding='utf-8-sig')
metrics.to_csv(REPORTS/'mix02_tool_ablation_metrics.csv',index=False,encoding='utf-8-sig')
print('supported gold families',families)
print('base production logistic top1 reproduction',int(sum(r['top1_correct'] for r in prediction_rows if r['tool_variant']=='E hard category + prior (prior 80%)')),'/18')
print(metrics.to_string(index=False))
