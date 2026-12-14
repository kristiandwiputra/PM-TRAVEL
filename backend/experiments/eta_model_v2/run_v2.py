"""Offline ETA V2 research. Never reads or writes production services."""
from __future__ import annotations

import csv
import hashlib
import json
import statistics
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

import joblib
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import sklearn
from sklearn.base import clone
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import LinearRegression, Ridge
from sklearn.metrics import r2_score

ROOT = Path(__file__).resolve().parent
EXP = ROOT.parent
FIG = ROOT / 'figures'
MOD = ROOT / 'models'
FULL = ('latitude','longitude','speed_kmh','distance_to_destination_m','elapsed_seconds','hour_of_day','rolling_avg_speed','cumulative_distance_m')
FEATURES = {'A8': FULL, 'B7': tuple(x for x in FULL if x != 'elapsed_seconds'),
            'C4': ('distance_to_destination_m','hour_of_day','rolling_avg_speed','cumulative_distance_m')}
DIRECTIONS = {'H_to_TK': 'Hajimena -> Tanjung Karang', 'TK_to_H': 'Tanjung Karang -> Hajimena'}
FILES = {'night_H_to_TK':EXP/'eta_preprocessed/base_H_to_TK.csv',
         'night_TK_to_H':EXP/'eta_preprocessed/base_TK_to_H.csv',
         'dawn':EXP/'eta_independent_2026-12-14/features.csv',
         'evening':EXP/'eta_independent_2026-12-14_evening/features.csv'}
V1 = EXP/'eta_hajimena_tanjungkarang_training/outputs/models'
V1_FILES = {d:V1/f'base_{d}_random_forest_refit.joblib' for d in DIRECTIONS}
MODELS = {
 'V1_RF_clone': (RandomForestRegressor(n_estimators=150,max_depth=4,min_samples_leaf=8,max_features=.75,random_state=42,n_jobs=1),'A8'),
 'V1_GB_clone': (GradientBoostingRegressor(n_estimators=100,learning_rate=.05,max_depth=2,min_samples_leaf=8,subsample=1.,random_state=42),'A8'),
 'RF_regularized_A': (RandomForestRegressor(n_estimators=100,max_depth=3,min_samples_leaf=10,min_samples_split=20,max_features=.7,random_state=42,n_jobs=1),'A8'),
 'RF_regularized_B': (RandomForestRegressor(n_estimators=200,max_depth=5,min_samples_leaf=5,min_samples_split=10,max_features='sqrt',random_state=42,n_jobs=1),'B7'),
 'RF_regularized_C': (RandomForestRegressor(n_estimators=100,max_depth=3,min_samples_leaf=10,min_samples_split=20,max_features=1.,random_state=42,n_jobs=1),'C4'),
 'GB_regularized_A': (GradientBoostingRegressor(n_estimators=50,learning_rate=.03,max_depth=1,min_samples_leaf=10,subsample=.7,random_state=42),'A8'),
 'GB_regularized_B': (GradientBoostingRegressor(n_estimators=100,learning_rate=.05,max_depth=2,min_samples_leaf=5,subsample=.85,random_state=42),'B7'),
 'GB_regularized_C': (GradientBoostingRegressor(n_estimators=50,learning_rate=.03,max_depth=1,min_samples_leaf=10,subsample=.7,random_state=42),'C4'),
 'Linear_C': (LinearRegression(),'C4'), 'Ridge_C': (Ridge(alpha=1000.),'C4'),
}
# Predeclared: select by inner equal-run live MAE, tie within 5 s favors simpler.
# Evening data are untouched until this development-only decision is frozen.
COMPLEXITY = {name:i for i,name in enumerate(('baseline','Linear_C','Ridge_C','RF_regularized_C','GB_regularized_C','RF_regularized_B','GB_regularized_B','RF_regularized_A','GB_regularized_A','V1_RF_clone','V1_GB_clone'))}

def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def read(path):
    with path.open(encoding='utf-8-sig',newline='') as f: return list(csv.DictReader(f))
def write(name,rows):
    if not rows: return
    with (ROOT/name).open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def direction(row):
    for key,value in DIRECTIONS.items():
        if row['direction']==value: return key
    raise ValueError(row['direction'])
def load():
    pools=defaultdict(list)
    manifest=[]
    for source,path in FILES.items():
        rows=read(path)
        for r in rows:
            d=direction(r)
            r=dict(r,run_key=source+':'+r['run_id'],route_direction=d,source=source)
            if any(not np.isfinite(float(r[f])) for f in (*FULL,'remaining_time_seconds')): raise ValueError(f'Nonfinite {source}')
            if float(r['remaining_time_seconds'])<0: raise ValueError(f'Negative target {source}')
            pools[source].append(r)
        for run in sorted({r['run_id'] for r in rows}):
            part=[r for r in rows if r['run_id']==run]
            ages=np.array([float(r['position_age_seconds']) for r in part]);obs=sorted(datetime.fromisoformat(r['observed_wib']) for r in part)
            manifest.append({'source':source,'run_id':run,'direction':direction(part[0]),'rows':len(part),
                'gps_age_le_30_percent':round(100*np.mean((ages>=0)&(ages<=30)),1),
                'gps_age_le_60_percent':round(100*np.mean((ages>=0)&(ages<=60)),1),
                'max_observed_gap_seconds':max([(b-a).total_seconds() for a,b in zip(obs,obs[1:])] or [0]),
                'quality':'development_primary' if source.startswith('night') else ('development_conditional' if source=='dawn' else 'final_holdout_exploratory'),
                'data_sha256':sha(path)})
    for d in DIRECTIONS:
        assert len({r['run_key'] for r in pools['night_'+d]})==3
    assert len({r['run_key'] for r in pools['dawn']})==2
    assert len({r['run_key'] for r in pools['evening']})==4
    write('dataset_manifest.csv',manifest)
    (ROOT/'hashes.json').write_text(json.dumps({'inputs':{k:sha(p) for k,p in FILES.items()},
        'v1_before':{k:sha(p) for k,p in V1_FILES.items()}},indent=2),encoding='utf-8')
    return pools
def xy(rows,feat): return np.array([[float(r[f]) for f in feat] for r in rows]),np.array([float(r['remaining_time_seconds']) for r in rows])
def durations(rows):
    by=defaultdict(list)
    for r in rows: by[r['run_key']].append(float(r['remaining_time_seconds'])+float(r['elapsed_seconds']))
    return statistics.median(statistics.median(v) for v in by.values())
def forecast(train,test,name):
    if name=='baseline': return np.maximum(0,durations(train)-np.array([float(r['elapsed_seconds']) for r in test])),None
    est,setting=MODELS[name];feat=FEATURES[setting]
    x,y=xy(train,feat);xt,_=xy(test,feat)
    fitted=clone(est).fit(x,y)
    return np.maximum(0,fitted.predict(xt)),fitted
def evaluate(train,test,name,phase,held_out,variant):
    pred,model=forecast(train,test,name)
    p=[]
    for row,value in zip(test,pred):
        actual=float(row['remaining_time_seconds']);age=max(0.,float(row['position_age_seconds']))
        available=datetime.fromisoformat(row['available_at_wib']);finish=datetime.fromisoformat(row['observed_wib'])+timedelta(seconds=actual)
        live=available<finish and age<=60
        p.append({'variant':variant,'phase':phase,'direction':row['route_direction'],'run_key':row['run_key'],
            'held_out_run':held_out,'model':name,'message_id':row['message_id'],
            'observed_wib':row['observed_wib'],'available_at_wib':row['available_at_wib'],
            'age_seconds':round(age,3),'actual_observed_seconds':actual,'predicted_observed_seconds':round(float(value),3),
            'actual_live_seconds':max(0,actual-age),'predicted_live_seconds':round(max(0,float(value)-age),3),
            'live_available':int(live)})
    return p,model
def metrics(pred):
    out=[];groups=defaultdict(list)
    for p in pred: groups[(p['variant'],p['phase'],p['direction'],p['run_key'],p['model'])].append(p)
    for (variant,phase,direction,run,model),part in groups.items():
        for clock in ('observed','live'):
            use=part if clock=='observed' else [p for p in part if p['live_available']]
            if not use: continue
            y=np.array([p[f'actual_{clock}_seconds'] for p in use],float);a=np.array([p[f'predicted_{clock}_seconds'] for p in use],float);e=a-y
            mask=y>=60
            out.append({'variant':variant,'phase':phase,'direction':direction,'run_key':run,'model':model,'clock':clock,
                'samples':len(use),'mae_seconds':round(float(np.mean(abs(e))),3),'rmse_seconds':round(float(np.sqrt(np.mean(e*e))),3),
                'r2':round(float(r2_score(y,a)),4) if len(y)>1 and np.var(y)>0 else '',
                'mape_percent':round(float(100*np.mean(abs(e[mask])/y[mask])),3) if mask.any() else '',
                'mape_excluded':int((~mask).sum()),'median_absolute_error_seconds':round(float(np.median(abs(e))),3),
                'mean_signed_error_seconds':round(float(np.mean(e)),3),'within_30_percent':round(float(100*np.mean(abs(e)<=30)),2),
                'within_60_percent':round(float(100*np.mean(abs(e)<=60)),2),'within_120_percent':round(float(100*np.mean(abs(e)<=120)),2),
                'eligible_packet_percent':round(100*sum(p['live_available'] for p in part)/len(part),2)})
    return out
def select(scores):
    ranked=sorted(scores,key=lambda n:(scores[n],COMPLEXITY[n]))
    best=scores[ranked[0]]
    return min((n for n in ranked if scores[n]<=best+5),key=lambda n:(COMPLEXITY[n],scores[n]))
def run_folds(rows,variant,direction):
    runs=sorted({r['run_key'] for r in rows});pred=[];inner=[];outer=[]
    for held in runs:
        train=[r for r in rows if r['run_key']!=held];test=[r for r in rows if r['run_key']==held]
        inner_runs=sorted({r['run_key'] for r in train});scores={}
        for name in ('baseline',*MODELS):
            fold_scores=[]
            for i in inner_runs:
                fit=[r for r in train if r['run_key']!=i];val=[r for r in train if r['run_key']==i]
                pp,_=evaluate(fit,val,name,'inner',i,variant)
                mm=metrics(pp);live=next((m['mae_seconds'] for m in mm if m['clock']=='live'),None)
                score=live if live is not None else next(m['mae_seconds'] for m in mm if m['clock']=='observed')
                fold_scores.append(score)
                inner.append({'variant':variant,'direction':direction,'outer_held_out':held,'inner_held_out':i,'model':name,'mae_seconds':score})
            scores[name]=statistics.mean(fold_scores)
        chosen=select(scores)
        outer.append({'variant':variant,'direction':direction,'held_out_run':held,'selected_model':chosen,'inner_score_seconds':round(scores[chosen],3)})
        nested,_=evaluate(train,test,chosen,'outer',held,variant)
        all_nested=[dict(row,model='nested_selected') for row in nested]
        pred+=all_nested
        for name in ('baseline','V1_RF_clone','V1_GB_clone',chosen):
            if name in {p['model'] for p in pred if p['held_out_run']==held and p['variant']==variant}: continue
            pp,_=evaluate(train,test,name,'outer',held,variant);pred+=pp
    return pred,inner,outer
def main():
    ROOT.mkdir(exist_ok=True);FIG.mkdir(exist_ok=True);MOD.mkdir(exist_ok=True)
    pools=load();all_pred=[];all_inner=[];all_outer=[];decisions=[]
    for d in DIRECTIONS:
        primary=pools['night_'+d];extended=primary+[r for r in pools['dawn'] if r['route_direction']==d]
        for variant,rows in [('quality',primary),('extended',extended)]:
            pp,ii,oo=run_folds(rows,variant,d);all_pred+=pp;all_inner+=ii;all_outer+=oo
            for name in ('V1_RF_clone','V1_GB_clone'):
                train_pred,_=evaluate(rows,rows,name,'train_refit','none',variant)
                all_pred+=train_pred
        # Final specification frozen on development data only: modal nested winner
        # in the quality pool; if tied choose simpler. Extended data are a sensitivity analysis.
        votes=defaultdict(int)
        for r in all_outer:
            if r['direction']==d and r['variant']=='quality': votes[r['selected_model']]+=1
        chosen=min(votes,key=lambda n:(-votes[n],COMPLEXITY[n]))
        # Predeclared safety gate: at least 2 of 3 outer folds must independently
        # select the same non-baseline candidate. Otherwise retain deployed V1.
        selected=chosen if votes[chosen]>=2 and chosen!='baseline' else 'V1_RF_clone'
        decisions.append({'direction':d,'development_winner':chosen,'deployed_candidate':selected,'quality_runs':3,
            'extended_runs':4,'selection_rule':'at least 2/3 quality outer folds must select same non-baseline candidate; evening untouched'})
    # Freeze decision before opening the evening holdout.
    write('development_decision.csv',decisions)
    for item in decisions:
        d=item['direction'];name=item['development_winner'];train=pools['night_'+d]
        if name not in ('V1_RF_clone','baseline'):
            est,setting=MODELS[name];feat=FEATURES[setting];x,y=xy(train,feat);fitted=clone(est).fit(x,y)
            meta={'direction':d,'algorithm':type(fitted).__name__,'features_in_order':list(feat),'variant':'v2_quality_'+d,
                'artifact_type':'refit_all_eligible_runs_not_a_cv_fold','hyperparameters':fitted.get_params(),
                'training_runs':sorted({r['run_key'] for r in train}),'sklearn_version':sklearn.__version__,
                'numpy_version':np.__version__,'joblib_version':joblib.__version__,
                'limitations':'prototype; three training trips per direction; minute-precision arrival labels'}
            path=MOD/f'{d}_{name}_refit.joblib';joblib.dump({'estimator':fitted,'metadata':meta},path)
            (MOD/f'{d}_{name}_refit.json').write_text(json.dumps(meta,indent=2,default=str),encoding='utf-8')
            item['research_candidate_path']=str(path.relative_to(ROOT));item['research_candidate_sha256']=sha(path)
        item['artifact_path']=str(V1_FILES[d].relative_to(EXP)) if item['deployed_candidate']=='V1_RF_clone' else item['research_candidate_path']
        item['artifact_sha256']=sha(V1_FILES[d]) if item['deployed_candidate']=='V1_RF_clone' else item['research_candidate_sha256']
    write('final_model_decision.csv',decisions)
    # Final holdout is evaluated only after the decision is persisted.
    for d in DIRECTIONS:
        train=pools['night_'+d];test=[r for r in pools['evening'] if r['route_direction']==d]
        selected=next(x['deployed_candidate'] for x in decisions if x['direction']==d)
        for run in sorted({r['run_key'] for r in test}):
            part=[r for r in test if r['run_key']==run]
            for name in ('baseline','V1_RF_clone','V1_GB_clone',selected):
                if any(p['phase']=='evening_holdout' and p['run_key']==run and p['model']==name for p in all_pred): continue
                # Compare frozen V1 refit (not cloned on night rows) to V2 refit.
                if name in ('V1_RF_clone','V1_GB_clone'):
                    variant='base_'+d;algorithm='random_forest' if name=='V1_RF_clone' else 'gradient_boosting'
                    artifact=joblib.load(V1/f'{variant}_{algorithm}_refit.joblib');est=artifact['estimator'];feat=FULL
                    x,_=xy(part,feat);values=np.maximum(0,est.predict(x));pp=[]
                    for r,v in zip(part,values):
                        actual=float(r['remaining_time_seconds']);age=max(0,float(r['position_age_seconds']))
                        available=datetime.fromisoformat(r['available_at_wib']);finish=datetime.fromisoformat(r['observed_wib'])+timedelta(seconds=actual)
                        pp.append({'variant':'final','phase':'evening_holdout','direction':d,'run_key':run,'held_out_run':run,'model':name,
                            'message_id':r['message_id'],'observed_wib':r['observed_wib'],'available_at_wib':r['available_at_wib'],
                            'age_seconds':round(age,3),'actual_observed_seconds':actual,'predicted_observed_seconds':round(float(v),3),
                            'actual_live_seconds':max(0,actual-age),'predicted_live_seconds':round(max(0,float(v)-age),3),
                            'live_available':int(available<finish and age<=60)})
                elif name!='baseline' and name!='V1_RF_clone':
                    artifact=joblib.load(MOD/f'{d}_{name}_refit.joblib');est=artifact['estimator'];feat=tuple(artifact['metadata']['features_in_order']);x,_=xy(part,feat)
                    values=np.maximum(0,est.predict(x));pp=[]
                    for r,v in zip(part,values):
                        actual=float(r['remaining_time_seconds']);age=max(0,float(r['position_age_seconds']))
                        available=datetime.fromisoformat(r['available_at_wib']);finish=datetime.fromisoformat(r['observed_wib'])+timedelta(seconds=actual)
                        pp.append({'variant':'final','phase':'evening_holdout','direction':d,'run_key':run,'held_out_run':run,'model':name,
                            'message_id':r['message_id'],'observed_wib':r['observed_wib'],'available_at_wib':r['available_at_wib'],
                            'age_seconds':round(age,3),'actual_observed_seconds':actual,'predicted_observed_seconds':round(float(v),3),
                            'actual_live_seconds':max(0,actual-age),'predicted_live_seconds':round(max(0,float(v)-age),3),
                            'live_available':int(available<finish and age<=60)})
                else: pp,_=evaluate(train,part,name,'evening_holdout',run,'final')
                all_pred+=pp
    mm=metrics(all_pred)
    write('inner_folds.csv',all_inner);write('outer_folds.csv',all_outer);write('predictions.csv',all_pred);write('metrics.csv',mm)
    summary=[]
    for key in sorted({(r['variant'],r['phase'],r['direction'],r['model'],r['clock']) for r in mm}):
        part=[r for r in mm if (r['variant'],r['phase'],r['direction'],r['model'],r['clock'])==key]
        summary.append(dict(zip(('variant','phase','direction','model','clock'),key),runs=len(part),
            mae_seconds=round(statistics.mean(r['mae_seconds'] for r in part),3),
            rmse_seconds=round(statistics.mean(r['rmse_seconds'] for r in part),3),
            r2_mean=round(statistics.mean(r['r2'] for r in part if r['r2']!=''),4) if any(r['r2']!='' for r in part) else '',
            mape_percent=round(statistics.mean(r['mape_percent'] for r in part if r['mape_percent']!=''),3) if any(r['mape_percent']!='' for r in part) else '',
            bias_seconds=round(statistics.mean(r['mean_signed_error_seconds'] for r in part),3),
            within_30_percent=round(statistics.mean(r['within_30_percent'] for r in part),2),
            within_60_percent=round(statistics.mean(r['within_60_percent'] for r in part),2),
            within_120_percent=round(statistics.mean(r['within_120_percent'] for r in part),2),
            eligible_packet_percent=round(statistics.mean(r['eligible_packet_percent'] for r in part),2)))
    write('summary.csv',summary)
    for d in DIRECTIONS:
        part=[r for r in summary if r['direction']==d and r['clock']=='live' and r['phase'] in ('outer','evening_holdout')]
        labels=[f"{r['variant']} {r['model']}" for r in part];values=[r['mae_seconds'] for r in part]
        fig,ax=plt.subplots(figsize=(max(9,len(part)*1.1),5));bars=ax.bar(range(len(part)),values,color='#346b83');ax.set_xticks(range(len(part)),labels,rotation=45,ha='right');ax.set_ylabel('MAE (detik)');ax.set_title(f'ETA {d}: validasi per perjalanan vs uji sore');ax.bar_label(bars,fmt='%.1f');fig.tight_layout();fig.savefig(FIG/f'mae_{d}.png',dpi=300);plt.close(fig)
    hashes=json.loads((ROOT/'hashes.json').read_text(encoding='utf-8'));hashes['v1_after']={k:sha(p) for k,p in V1_FILES.items()}
    if hashes['v1_before']!=hashes['v1_after']: raise ValueError('V1 model changed')
    hashes['v2']={p.name:sha(p) for p in MOD.glob('*.joblib')}
    (ROOT/'hashes.json').write_text(json.dumps(hashes,indent=2),encoding='utf-8')
    print(json.dumps({'decisions':decisions,'summary':[r for r in summary if r['phase']=='evening_holdout' and r['clock']=='live']},indent=2))

if __name__=='__main__': main()
