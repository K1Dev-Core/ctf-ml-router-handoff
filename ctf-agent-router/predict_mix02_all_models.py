from pathlib import Path
import json
import numpy as np
import pandas as pd
from scipy.special import expit
from sklearn.pipeline import Pipeline
from compare_algorithms import (features,cat_estimator,tool_estimator,tool_raw_scores)
ROOT=Path(__file__).parent; DATA=ROOT/'data'
source=pd.read_csv(DATA/'training_category.csv').fillna('')
inputs=pd.read_csv(DATA/'mix02_challenges_input.csv',encoding='utf-8-sig').fillna('')
x_train=source.description.astype(str).to_numpy(); y_train=source.label_category.astype(str).to_numpy()
x_test=inputs.model_input.astype(str).to_numpy()
cat_names=('ComplementNB','MultinomialNB','BernoulliNB','LogisticRegression','LinearSVC','SGD hinge','SGD log-loss','RidgeClassifier','KNN cosine','RandomForest')
cat_predictions={}; category_models={}
for name in cat_names:
    model=Pipeline([('features',features()),('classifier',cat_estimator(name))]).fit(x_train,y_train)
    cat_predictions[name]=model.predict(x_test)
    category_models[name]=model
    print('fit category',name,flush=True)

cat_out=inputs[['case','challenge','prompt','artifact_names']].copy()
for name in cat_names: cat_out[f'pred_{name.replace(" ","_")}']=cat_predictions[name]
cat_matrix=np.array([cat_predictions[n] for n in cat_names]).T
cat_out['category_vote_count']=np.array([max(np.sum(row==c) for c in set(row)) for row in cat_matrix])
cat_out['category_consensus']=pd.Series([pd.Series(row).value_counts().index[0] for row in cat_matrix])
cat_out['no_ground_truth_note']='No official category labels were provided; predictions only, no accuracy score.'
cat_out.to_csv(DATA/'mix02_category_predictions.csv',index=False,encoding='utf-8-sig')

train_tools=pd.read_csv(DATA/'training_tools_weak.csv').fillna('')
labels=train_tools.label_tool_families.map(lambda v:json.loads(v) if isinstance(v,str) and v.strip() else [])
families=sorted({tag for arr in labels for tag in arr})
y_tool=np.zeros((len(train_tools),len(families)),dtype=int); fam_idx={v:i for i,v in enumerate(families)}
for i,arr in enumerate(labels):
    for label in arr:
        if label in fam_idx:y_tool[i,fam_idx[label]]=1
train_cat=train_tools.visible_category.astype(str).to_numpy()
global_prior=y_tool.mean(axis=0)
by_cat={c:y_tool[train_cat==c].mean(axis=0) for c in sorted(set(train_cat))}
# Use the current production category model as the cascade input to each candidate tool ranker.
prod_categories=cat_predictions['ComplementNB']
tool_names=('OvR LogisticRegression','OvR LinearSVC','OvR ComplementNB','OvR MultinomialNB','OvR BernoulliNB','OvR SGD log-loss','OvR SGD hinge','OvR RidgeClassifier','OvR RandomForest','OvR ExtraTrees')
rows=[]
for name in tool_names:
    model_x=np.array([f'visible_category_{c}\n{d}' for c,d in zip(train_cat,train_tools.description.astype(str))],dtype=object)
    model=Pipeline([('features',features()),('classifier',tool_estimator(name))]).fit(model_x,y_tool)
    test_x=[f'visible_category_{c}\n{d}' for c,d in zip(prod_categories,inputs.model_input.astype(str))]
    raw=tool_raw_scores(model,test_x)
    transformed=expit(raw) if name in ('OvR LinearSVC','OvR SGD log-loss','OvR SGD hinge','OvR RidgeClassifier') else raw
    priors=np.vstack([by_cat.get(c,global_prior) for c in prod_categories])
    scores=(priors+0.25*transformed)/(1+0.25)
    for i,score in enumerate(scores):
        order=np.argsort(score)[::-1][:3]
        rows.append({'case':inputs.iloc[i]['case'],'challenge':inputs.iloc[i]['challenge'],'category_model_used':'ComplementNB (production/current)','predicted_category':prod_categories[i],
                     'tool_model':name,'rank1_family':families[order[0]],'rank1_score':round(float(score[order[0]]),5),
                     'rank2_family':families[order[1]],'rank2_score':round(float(score[order[1]]),5),
                     'rank3_family':families[order[2]],'rank3_score':round(float(score[order[2]]),5),
                     'score_note':'Ranking score, not calibrated probability; weak technique-tag labels.'})
    print('fit tool',name,flush=True)
pd.DataFrame(rows).to_csv(DATA/'mix02_tool_predictions_all_models.csv',index=False,encoding='utf-8-sig')
print('wrote category rows',len(cat_out),'tool rows',len(rows),'families',families)
