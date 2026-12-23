"""Grouped-CV comparison for CTF category and weak tool-family models."""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.special import expit
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.naive_bayes import BernoulliNB, ComplementNB, MultinomialNB
from sklearn.linear_model import LogisticRegression, RidgeClassifier, SGDClassifier
from sklearn.svm import LinearSVC
from sklearn.neighbors import KNeighborsClassifier
from sklearn.ensemble import ExtraTreesClassifier, RandomForestClassifier
from sklearn.multiclass import OneVsRestClassifier
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.metrics import accuracy_score, f1_score

ROOT=Path(__file__).parent
DATA=ROOT/'data'; REPORTS=ROOT/'reports'
SEEDS=(13,29,47,61,79); N_SPLITS=4
CATEGORIES=['crypto','forensics','misc','pwn','rev','web']

def features():
    return FeatureUnion([
        ('word',TfidfVectorizer(ngram_range=(1,2),min_df=1,max_features=8000,sublinear_tf=True,strip_accents='unicode')),
        ('char',TfidfVectorizer(analyzer='char',ngram_range=(3,5),min_df=1,max_features=8000,sublinear_tf=True)),
    ])

def cat_estimator(name):
    if name=='ComplementNB': return ComplementNB(alpha=0.1)
    if name=='MultinomialNB': return MultinomialNB(alpha=0.1)
    if name=='LogisticRegression': return LogisticRegression(C=1.0,class_weight='balanced',max_iter=2000,solver='lbfgs',random_state=42)
    if name=='LinearSVC': return LinearSVC(C=0.5,class_weight='balanced',random_state=42)
    if name=='BernoulliNB': return BernoulliNB(alpha=0.1)
    if name=='SGD hinge': return SGDClassifier(loss='hinge',alpha=1e-4,class_weight='balanced',max_iter=2000,tol=1e-3,random_state=42)
    if name=='SGD log-loss': return SGDClassifier(loss='log_loss',alpha=1e-4,class_weight='balanced',max_iter=2000,tol=1e-3,random_state=42)
    if name=='RidgeClassifier': return RidgeClassifier(class_weight='balanced',alpha=1.0)
    if name=='KNN cosine': return KNeighborsClassifier(n_neighbors=5,weights='distance',metric='cosine',algorithm='brute',n_jobs=-1)
    if name=='RandomForest': return RandomForestClassifier(n_estimators=100,max_depth=16,min_samples_leaf=2,max_features='sqrt',class_weight='balanced_subsample',n_jobs=-1,random_state=42)
    raise ValueError(name)

def cat_scores(model,x):
    clf=model.named_steps['classifier']
    return np.asarray(model.predict_proba(x) if hasattr(clf,'predict_proba') else model.decision_function(x))

def summarize(fold_rows,keys):
    return {k:{'mean':float(np.mean([r[k] for r in fold_rows])),'std':float(np.std([r[k] for r in fold_rows]))} for k in keys}

def compare_category():
    df=pd.read_csv(DATA/'training_category.csv').fillna('')
    x=df.description.astype(str).to_numpy(); y=df.label_category.astype(str).to_numpy(); groups=df.event_group.astype(str).to_numpy()
    rows=[]
    for name in ('ComplementNB','MultinomialNB','BernoulliNB','LogisticRegression','LinearSVC','SGD hinge','SGD log-loss','RidgeClassifier','KNN cosine','RandomForest'):
        folds=[]
        for seed in SEEDS:
            cv=StratifiedGroupKFold(n_splits=N_SPLITS,shuffle=True,random_state=seed)
            for tr,va in cv.split(x,y,groups):
                m=Pipeline([('features',features()),('classifier',cat_estimator(name))]).fit(x[tr],y[tr])
                pred=m.predict(x[va]); scores=cat_scores(m,x[va]); classes=list(m.named_steps['classifier'].classes_)
                rank=np.argsort(scores,axis=1)[:,-2:]
                top2=np.mean([y[va][i] in [classes[j] for j in rank[i]] for i in range(len(va))])
                folds.append({'accuracy':float(accuracy_score(y[va],pred)),
                              'macro_f1':float(f1_score(y[va],pred,labels=CATEGORIES,average='macro',zero_division=0)),
                              'weighted_f1':float(f1_score(y[va],pred,labels=CATEGORIES,average='weighted',zero_division=0)),
                              'top2_accuracy':float(top2)})
        rows.append({'model':name,'n_rows':len(df),'n_event_groups':int(len(set(groups))),
                     'protocol':'5 repeats x 4-fold StratifiedGroupKFold; event_group held out',
                     'metrics':summarize(folds,['accuracy','macro_f1','weighted_f1','top2_accuracy']),'fold_metrics':folds})
        print('CATEGORY',name,rows[-1]['metrics']['macro_f1']['mean'],rows[-1]['metrics']['top2_accuracy']['mean'],flush=True)
    return rows

def tool_estimator(name):
    if name=='OvR LogisticRegression': base=LogisticRegression(C=1.0,class_weight='balanced',max_iter=2000,solver='lbfgs',random_state=42)
    elif name=='OvR LinearSVC': base=LinearSVC(C=0.5,class_weight='balanced',random_state=42)
    elif name=='OvR ComplementNB': base=ComplementNB(alpha=0.1)
    elif name=='OvR SGD log-loss': base=SGDClassifier(loss='log_loss',alpha=1e-4,class_weight='balanced',max_iter=2000,tol=1e-3,random_state=42)
    elif name=='OvR SGD hinge': base=SGDClassifier(loss='hinge',alpha=1e-4,class_weight='balanced',max_iter=2000,tol=1e-3,random_state=42)
    elif name=='OvR BernoulliNB': base=BernoulliNB(alpha=0.1)
    elif name=='OvR MultinomialNB': base=MultinomialNB(alpha=0.1)
    elif name=='OvR RidgeClassifier': base=RidgeClassifier(class_weight='balanced',alpha=1.0)
    elif name=='OvR RandomForest': base=RandomForestClassifier(n_estimators=60,max_depth=12,min_samples_leaf=2,max_features='sqrt',class_weight='balanced_subsample',n_jobs=-1,random_state=42)
    elif name=='OvR ExtraTrees': base=ExtraTreesClassifier(n_estimators=60,max_depth=12,min_samples_leaf=2,max_features='sqrt',class_weight='balanced',n_jobs=-1,random_state=42)
    else: raise ValueError(name)
    return OneVsRestClassifier(base)

def tool_raw_scores(m,x):
    clf=m.named_steps['classifier']
    if hasattr(clf,'decision_function'): return np.asarray(m.decision_function(x)).reshape(len(x),-1)
    return np.asarray(m.predict_proba(x)).reshape(len(x),-1)

def rank_metrics(score,y,k=3):
    rec=[]; prec=[]; hit=[]
    for s,t in zip(score,y):
        order=np.argsort(s)[::-1]; truth=set(np.flatnonzero(t)); overlap=len(set(order[:k])&truth)
        rec.append(overlap/max(1,len(truth))); prec.append(overlap/k); hit.append(int(order[0] in truth))
    return {'recall_at_3':float(np.mean(rec)),'precision_at_3':float(np.mean(prec)),'hit_at_1':float(np.mean(hit))}

def compare_tools():
    df=pd.read_csv(DATA/'training_tools_weak.csv').fillna('')
    # labels are JSON arrays in CSV
    labs=df.label_tool_families.map(lambda v:json.loads(v) if isinstance(v,str) and v.strip() else [])
    families=sorted({lab for arr in labs for lab in arr})
    x=np.array([f"visible_category_{cat}\n{desc}" for cat,desc in zip(df.visible_category.astype(str),df.description.astype(str))],dtype=object)
    cats=df.visible_category.astype(str).to_numpy(); groups=df.event_group.astype(str).to_numpy()
    y=np.zeros((len(df),len(families)),dtype=int)
    fmap={v:i for i,v in enumerate(families)}
    for i,arr in enumerate(labs):
        for label in arr:
            if label in fmap: y[i,fmap[label]]=1
    rows=[]
    for name in ('OvR LogisticRegression','OvR LinearSVC','OvR ComplementNB','OvR MultinomialNB','OvR BernoulliNB','OvR SGD log-loss','OvR SGD hinge','OvR RidgeClassifier','OvR RandomForest','OvR ExtraTrees'):
        text_folds=[]; hybrid_folds=[]
        for seed in SEEDS:
            cv=StratifiedGroupKFold(n_splits=N_SPLITS,shuffle=True,random_state=seed)
            for tr,va in cv.split(x,cats,groups):
                m=Pipeline([('features',features()),('classifier',tool_estimator(name))]).fit(x[tr],y[tr])
                raw=tool_raw_scores(m,x[va])
                text_score=expit(raw) if name in ('OvR LinearSVC','OvR SGD log-loss','OvR SGD hinge','OvR RidgeClassifier') else raw
                text_folds.append(rank_metrics(text_score,y[va]))
                # Same category-frequency prior blend as deployed router (alpha=.25).
                global_prior=y[tr].mean(axis=0)
                prior=np.vstack([y[tr][cats[tr]==c].mean(axis=0) if np.any(cats[tr]==c) else global_prior for c in cats[va]])
                hybrid_folds.append(rank_metrics(prior+0.25*text_score,y[va]))
        rows.append({'model':name,'n_rows':len(df),'n_event_groups':int(len(set(groups))),'n_families':len(families),'families':families,
                     'protocol':'5 repeats x 4-fold StratifiedGroupKFold; event_group held out; visible category provided',
                     'text_only':summarize(text_folds,['recall_at_3','precision_at_3','hit_at_1']),
                     'production_prior_blend_alpha_0_25':summarize(hybrid_folds,['recall_at_3','precision_at_3','hit_at_1']),
                     'text_only_folds':text_folds,'hybrid_folds':hybrid_folds})
        print('TOOLS',name,rows[-1]['text_only']['recall_at_3']['mean'],rows[-1]['production_prior_blend_alpha_0_25']['recall_at_3']['mean'],flush=True)
    return rows,families

def main():
    category=compare_category(); tools,families=compare_tools()
    REPORTS.mkdir(exist_ok=True)
    out={'category_protocol':'5 repeated 4-fold StratifiedGroupKFold by event_group; same word+char TF-IDF features',
         'tool_protocol':'5 repeated 4-fold StratifiedGroupKFold by event_group; category provided to tool model; weak technique-tag proxy labels',
         'category_models':category,'tool_models':tools,
         'caveats':['tool-family labels are weak mappings from technique tags, not observed tool use',
                    'tool CV provides gold visible category, so it measures category-conditioned ranking rather than the full predicted-category cascade',
                    'metrics are fold means on small CTF training data; differences can be noisy']}
    (REPORTS/'algorithm_comparison_grouped_cv.json').write_text(json.dumps(out,indent=2),encoding='utf-8')
    # concise table CSV for chart/report use
    flat=[]
    for r in category:
        flat.append({'task':'category','model':r['model'],'primary_metric':'macro_f1','primary_mean':r['metrics']['macro_f1']['mean'],'primary_std':r['metrics']['macro_f1']['std'],'secondary_metric':'top2_accuracy','secondary_mean':r['metrics']['top2_accuracy']['mean'],'secondary_std':r['metrics']['top2_accuracy']['std'],'n_rows':r['n_rows']})
    for r in tools:
        m=r['production_prior_blend_alpha_0_25']['recall_at_3']
        flat.append({'task':'tool_family','model':r['model'],'primary_metric':'recall_at_3_prior_blend','primary_mean':m['mean'],'primary_std':m['std'],'secondary_metric':'hit_at_1_prior_blend','secondary_mean':r['production_prior_blend_alpha_0_25']['hit_at_1']['mean'],'secondary_std':r['production_prior_blend_alpha_0_25']['hit_at_1']['std'],'n_rows':r['n_rows']})
    pd.DataFrame(flat).to_csv(REPORTS/'algorithm_comparison_summary.csv',index=False,encoding='utf-8-sig')
    print('SAVED',REPORTS/'algorithm_comparison_grouped_cv.json',REPORTS/'algorithm_comparison_summary.csv')
if __name__=='__main__': main()

