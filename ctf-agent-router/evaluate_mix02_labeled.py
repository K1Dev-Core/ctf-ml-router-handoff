from pathlib import Path
import json
import numpy as np
import pandas as pd
from sklearn.pipeline import Pipeline
from sklearn.metrics import accuracy_score,f1_score,precision_recall_fscore_support,confusion_matrix
from compare_algorithms import features,cat_estimator,cat_scores
ROOT=Path(__file__).parent;DATA=ROOT/'data';REPORTS=ROOT/'reports'
classes=['crypto','forensics','misc','pwn','rev','web']
train=pd.read_csv(DATA/'training_category.csv').fillna('')
inputs=pd.read_csv(DATA/'mix02_challenges_input.csv',encoding='utf-8-sig').fillna('')
gold=pd.read_csv(DATA/'mix02_ground_truth.csv',encoding='utf-8-sig').fillna('')
old=pd.read_csv(DATA/'mix02_category_predictions.csv',encoding='utf-8-sig').fillna('')
y=gold.gold_category.astype(str).to_numpy(); xtr=train.description.astype(str).to_numpy(); xt=inputs.model_input.astype(str).to_numpy()
models=('ComplementNB','MultinomialNB','BernoulliNB','LogisticRegression','LinearSVC','SGD hinge','SGD log-loss','RidgeClassifier','KNN cosine','RandomForest')
rows=[]; scored=inputs[['case','challenge','prompt','artifact_names']].copy(); scored['gold_category']=y
perclass=[]; confs={}; predictions_by_model={}
for name in models:
 m=Pipeline([('features',features()),('classifier',cat_estimator(name))]).fit(xtr,train.label_category.astype(str).to_numpy())
 pred=m.predict(xt); raw=cat_scores(m,xt); labels=list(m.named_steps['classifier'].classes_)
 scores=np.zeros((len(xt),len(classes)))
 for j,c in enumerate(labels): scores[:,classes.index(c)]=raw[:,j]
 order=np.argsort(scores,axis=1)[:,::-1]
 top2=[[classes[j] for j in r[:2]] for r in order]
 predictions_by_model[name]=pred
 scored[f'pred_{name.replace(" ","_")}']=pred
 scored[f'top2_{name.replace(" ","_")}']=['|'.join(a) for a in top2]
 prev=old[f'pred_{name.replace(" ","_")}'].astype(str).to_numpy()
 print('retrain_match',name,int(np.sum(pred==prev)),'/',len(pred))
 metric={'model':name,'accuracy':float(accuracy_score(y,pred)),
         'macro_f1':float(f1_score(y,pred,labels=classes,average='macro',zero_division=0)),
         'weighted_f1':float(f1_score(y,pred,labels=classes,average='weighted',zero_division=0)),
         'top2_accuracy':float(np.mean([y[i] in top2[i] for i in range(len(y))]))}
 rows.append(metric)
 pr,re,f1,sup=precision_recall_fscore_support(y,pred,labels=classes,zero_division=0)
 for cat,pv,rv,fv,sv in zip(classes,pr,re,f1,sup): perclass.append({'model':name,'category':cat,'precision':float(pv),'recall':float(rv),'f1':float(fv),'support':int(sv)})
 confs[name]=confusion_matrix(y,pred,labels=classes).tolist()
# Evaluate majority vote with tie policy and top-2 by vote count
vote=np.zeros((len(y),len(classes)),dtype=int)
for p in predictions_by_model.values():
 for i,c in enumerate(p): vote[i,classes.index(c)]+=1
maj_correct=0; maj_tie_inclusive=0; vote_top2=0
for i,row in enumerate(vote):
 best=np.flatnonzero(row==row.max())
 if len(best)==1 and classes[best[0]]==y[i]: maj_correct+=1
 if any(classes[j]==y[i] for j in best):maj_tie_inclusive+=1
 ix=np.argsort(row)[::-1][:2]
 if y[i] in [classes[j] for j in ix]:vote_top2+=1
rows.append({'model':'MajorityVote','accuracy':maj_correct/len(y),'macro_f1':np.nan,'weighted_f1':np.nan,'top2_accuracy':vote_top2/len(y),
             'tie_inclusive_accuracy':maj_tie_inclusive/len(y),'tie_count':int(sum(len(np.flatnonzero(r==r.max()))>1 for r in vote))})
REPORTS.mkdir(exist_ok=True)
pd.DataFrame(rows).to_csv(REPORTS/'mix02_labeled_algorithm_metrics.csv',index=False,encoding='utf-8-sig')
pd.DataFrame(perclass).to_csv(REPORTS/'mix02_labeled_per_class_metrics.csv',index=False,encoding='utf-8-sig')
scored.to_csv(DATA/'mix02_category_predictions_scored.csv',index=False,encoding='utf-8-sig')
pd.DataFrame(vote,columns=classes).assign(case=gold.case,challenge=gold.challenge,gold_category=y).to_csv(REPORTS/'mix02_majority_vote_counts.csv',index=False,encoding='utf-8-sig')
(REPORTS/'mix02_labeled_confusion_matrices.json').write_text(json.dumps({'classes':classes,'matrices':confs},indent=2),encoding='utf-8')
print('\nMETRICS')
print(pd.DataFrame(rows).to_string(index=False))
