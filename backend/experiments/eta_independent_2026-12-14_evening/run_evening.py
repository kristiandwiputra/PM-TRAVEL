"""Independent evening ETA audit. Reads frozen artifacts and local AWS export only."""
from __future__ import annotations

import csv
import hashlib
import importlib.util
import itertools
import json
import math
import statistics
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from sklearn.metrics import r2_score

ROOT = Path(__file__).resolve().parent
EXPERIMENTS = ROOT.parent
RAW = ROOT / 'gps_raw_context_2026-12-14_evening.csv'
PRIOR_SCRIPT = EXPERIMENTS / 'eta_independent_2026-12-14' / 'run_independent_test.py'
spec = importlib.util.spec_from_file_location('prior_eta_independent', PRIOR_SCRIPT)
assert spec and spec.loader
prior = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prior)
TRAIN = EXPERIMENTS / 'eta_preprocessed'
OLD = EXPERIMENTS / 'eta_hajimena_tanjungkarang_training' / 'outputs'
DAWN = EXPERIMENTS / 'eta_independent_2026-12-14'
FIG = ROOT / 'figures'
WIB = timezone(timedelta(hours=7))

RUNS = {
    '1.1': ('H_to_TK', 17, 13, 17, 25),
    '1.2': ('TK_to_H', 17, 27, 17, 45),
    '2.1': ('H_to_TK', 17, 52, 18, 7),
    '2.2': ('TK_to_H', 18, 10, 18, 23),
}
MANUAL_WINDOWS = {
    '1.1': (('17:14', '17:19'), ('17:20', '17:22')),
    '1.2': (('17:27', '17:27'), ('17:33', '17:35'), ('17:36', '17:37')),
    '2.1': (('17:57', '17:59'), ('18:00', '18:02'), ('18:03', '18:04')),
    '2.2': (('18:14', '18:15'), ('18:19', '18:22')),
}
DIR_TEXT = {'H_to_TK': prior.prior.H_TO_TK, 'TK_to_H': prior.prior.TK_TO_H}
VARIANT = {'H_to_TK': 'base_H_to_TK', 'TK_to_H': 'base_TK_to_H'}
MODEL_NAMES = ('median_duration_baseline', 'random_forest', 'gradient_boosting')


def read(path):
    with Path(path).open(encoding='utf-8-sig', newline='') as file:
        return list(csv.DictReader(file))


def write(name, rows):
    if rows:
        prior.write_csv(ROOT / name, rows, list(rows[0]))


def now_runs():
    result = {}
    for run_id, (code, sh, sm, fh, fm) in RUNS.items():
        result[run_id] = {'direction': DIR_TEXT[code], 'variant': VARIANT[code],
                          'start': datetime(2026, 12, 14, sh, sm, tzinfo=WIB),
                          'finish': datetime(2026, 12, 14, fh, fm, tzinfo=WIB),
                          'status': 'unreviewed'}
    return result


def classify(validation, raw):
    for item in validation:
        item['boot_changes'] = max(0,item['boot_ids']-1)
        ordered = sorted(prior.run_rows(raw,prior.RUNS[item['run_id']]),key=lambda r:(r['received'],r['id']))
        item['received_observation_regressions'] = sum(
            b['observed'] < a['observed'] for a,b in zip(ordered,ordered[1:]))
        last_seq = {}
        seq_regressions = 0
        for row in ordered:
            boot = row['boot_id']
            seq_regressions += boot in last_seq and row['sequence_id'] < last_seq[boot]
            last_seq[boot] = row['sequence_id']
        item['sequence_regressions_by_boot'] = seq_regressions
        completeness = item['gps_points_nominal'] / item['expected_points_at_10s']
        item['completeness_percent'] = round(100 * completeness, 1)
        item['gps_age_le_30_percent'] = round(100 * sum(
            0 <= (row['received']-row['observed']).total_seconds() <= 30
            for row in prior.run_rows(raw, prior.RUNS[item['run_id']])) / item['gps_points_nominal'], 1)
        item['late_over_30_count'] = item['lag_over_30_seconds']
        item['out_of_order_count'] = item['received_observation_regressions']
        start_ok = item['first_origin_distance_m'] <= 500
        end_ok = item['last_destination_distance_m'] <= 500 or item['reference_reached_in_finish_minute']
        if (start_ok and end_ok and completeness >= .7 and item['max_observed_gap_seconds'] <= 90
                and item['invalid_gps'] == 0 and item['invalid_coordinates'] == 0):
            grade = 'primary_conditional_minute_labels'
        elif start_ok and end_ok and completeness >= .4:
            grade = 'exploratory_network_gaps'
        else:
            grade = 'exploratory_route_or_completeness_unverified'
        item['status'] = grade
        prior.RUNS[item['run_id']]['status'] = grade
    write('validation_summary.csv', validation)


def manual_delay_evidence(raw):
    evidence = []
    for run_id, windows in MANUAL_WINDOWS.items():
        rows = prior.run_rows(raw, prior.RUNS[run_id])
        for start_clock, end_clock in windows:
            sh, sm = map(int, start_clock.split(':'))
            eh, em = map(int, end_clock.split(':'))
            start = datetime(2026, 12, 14, sh, sm, tzinfo=WIB)
            end = datetime(2026, 12, 14, eh, em, tzinfo=WIB) + timedelta(minutes=1)
            part = [r for r in rows if start <= r['observed'] < end]
            lags = [(r['received']-r['observed']).total_seconds() for r in part]
            marks = [start, *[r['observed'] for r in part], end]
            max_gap = max((b-a).total_seconds() for a,b in zip(marks,marks[1:]))
            expected = int((end-start).total_seconds()/10)
            evidence.append({'run_id': run_id, 'manual_window_wib': f'{start_clock}-{end_clock}',
                             'gps_points_observed': len(part), 'expected_10s_points': expected,
                             'missing_vs_expected': max(0,expected-len(part)),
                             'max_gap_overlapping_seconds':round(max_gap,1),
                             'late_over_30': sum(x > 30 for x in lags),
                             'late_over_60': sum(x > 60 for x in lags),
                             'median_lag_seconds': round(statistics.median(lags), 1) if lags else '',
                             'max_lag_seconds': round(max(lags), 1) if lags else '',
                             'note': 'same-minute window is an event, not zero duration' if start_clock == end_clock else ''})
    write('manual_delay_evidence.csv', evidence)
    return evidence


def metrics(predictions, ticks):
    results = []
    for run_id in RUNS:
        run_ticks = [t for t in ticks if t['run_id'] == run_id]
        live_available = sum(t['eta_status'] in ('available', 'delayed') for t in run_ticks)
        fresh = sum(t['eta_status'] == 'available' for t in run_ticks)
        for model in MODEL_NAMES:
            subset = [p for p in predictions if p['run_id'] == run_id and p['model'] == model]
            for clock in ('observed', 'live'):
                eligible = subset if clock == 'observed' else [p for p in subset if float(p['position_age_seconds']) <= 60]
                if not eligible:
                    continue
                actual = np.array([float(p[f'actual_{clock}_seconds']) for p in eligible])
                predicted = np.array([float(p[f'predicted_{clock}_seconds']) for p in eligible])
                err = predicted - actual
                mape_mask = actual >= 60
                results.append({'run_id': run_id, 'status': prior.RUNS[run_id]['status'],
                                'direction': prior.RUNS[run_id]['direction'], 'model': model,
                                'clock': clock, 'samples': len(eligible),
                                'mae_seconds': float(np.mean(np.abs(err))),
                                'rmse_seconds': float(np.sqrt(np.mean(err**2))),
                                'r2': float(r2_score(actual, predicted)) if len(actual)>1 and np.var(actual)>0 else '',
                                'mape_percent': float(100*np.mean(np.abs(err[mape_mask])/actual[mape_mask])) if mape_mask.any() else '',
                                'mape_eligible': int(mape_mask.sum()), 'mape_excluded': int((~mape_mask).sum()),
                                'median_absolute_error_seconds': float(np.median(np.abs(err))),
                                'mean_signed_error_seconds': float(np.mean(err)),
                                'within_30s_percent': float(100*np.mean(np.abs(err)<=30)),
                                'within_60s_percent': float(100*np.mean(np.abs(err)<=60)),
                                'within_120s_percent': float(100*np.mean(np.abs(err)<=120)),
                                'gps_eta_available_10s_percent': 100*live_available/len(run_ticks),
                                'gps_fresh_10s_percent': 100*fresh/len(run_ticks)})
    write('metrics.csv', results)
    return results


def tick_status(ticks):
    result = []
    for row in ticks:
        age = float(row['gps_age_seconds']) if row['gps_age_seconds'] != '' else math.inf
        status = 'available' if age <= 30 else 'delayed' if age <= 60 else 'unavailable'
        result.append({**row, 'eta_status': status})
    write('live_availability.csv', result)
    return result


def aggregate(metric_rows):
    result = []
    for direction in DIR_TEXT.values():
        for model in MODEL_NAMES:
            for clock in ('observed', 'live'):
                rows = [r for r in metric_rows if r['direction']==direction and r['model']==model and r['clock']==clock]
                primary = [r for r in rows if r['status'].startswith('primary')]
                for scope, group in (('all', rows), ('primary_only', primary)):
                    if not group:
                        continue
                    total = sum(r['samples'] for r in group)
                    result.append({'direction':direction,'model':model,'clock':clock,'scope':scope,
                                   'runs':len(group),'samples':total,
                                   'equal_run_mae_seconds':statistics.mean(r['mae_seconds'] for r in group),
                                   'sample_weighted_mae_seconds':sum(r['mae_seconds']*r['samples'] for r in group)/total,
                                   'equal_run_rmse_seconds':statistics.mean(r['rmse_seconds'] for r in group),
                                   'sample_weighted_rmse_seconds':math.sqrt(sum(r['rmse_seconds']**2*r['samples'] for r in group)/total)})
    write('aggregate_metrics.csv', result)
    return result


def _errors_from_prediction_rows(rows, clock):
    if clock == 'live':
        rows = [r for r in rows if float(r['position_age_seconds']) <= 60]
    by_run = defaultdict(list)
    all_errors = []
    for row in rows:
        error = float(row[f'predicted_{clock}_seconds'])-float(row[f'actual_{clock}_seconds'])
        run_id = row.get('run_id') or row.get('held_out_run')
        by_run[run_id].append(error)
        all_errors.append(error)
    return {'runs':len(by_run), 'samples':len(all_errors),
            'sample_mae_seconds':statistics.mean(map(abs,all_errors)) if all_errors else float('nan'),
            'equal_run_mae_seconds':statistics.mean(statistics.mean(map(abs,e)) for e in by_run.values()) if by_run else float('nan'),
            'sample_rmse_seconds':math.sqrt(statistics.mean(e*e for e in all_errors)) if all_errors else float('nan')}


def in_sample_predictions(models, baselines):
    rows = []
    for code, variant in VARIANT.items():
        for row in read(TRAIN / f'{variant}.csv'):
            features = np.array([[float(row[name]) for name in prior.FEATURES]])
            actual = float(row['remaining_time_seconds'])
            age = float(row['position_age_seconds'])
            for model_name in MODEL_NAMES:
                pred = (max(0.0, baselines[variant]-float(row['elapsed_seconds']))
                        if model_name == 'median_duration_baseline'
                        else max(0.0,float(models[(variant,model_name)].predict(features)[0])))
                rows.append({'variant':variant,'direction':DIR_TEXT[code], 'run_id':row['run_id'],
                             'model':model_name,'position_age_seconds':age,
                             'actual_observed_seconds':actual,'predicted_observed_seconds':pred,
                             'actual_live_seconds':max(0.0,actual-age),
                             'predicted_live_seconds':max(0.0,pred-age)})
    return rows


def overfitting_table(models, baselines, evening_predictions):
    oof = read(OLD / 'oof_predictions.csv')
    dawn = read(DAWN / 'predictions.csv')
    train = in_sample_predictions(models, baselines)
    table = []
    for code, variant in VARIANT.items():
        for model_name in MODEL_NAMES:
            for clock in ('observed','live'):
                stages = [('training_in_sample',train),('logo_held_out_run',oof),
                          ('independent_dawn',dawn),('independent_evening',evening_predictions)]
                for stage, rows in stages:
                    part = [r for r in rows if r['model']==model_name and
                            (r.get('variant')==variant if stage in ('training_in_sample','logo_held_out_run')
                             else r['direction']==DIR_TEXT[code])]
                    summary = _errors_from_prediction_rows(part,clock)
                    table.append({'direction':DIR_TEXT[code], 'variant':variant, 'model':model_name,
                                  'clock':clock,'stage':stage, **summary,
                                  'note':'refit in-sample, optimistic' if stage=='training_in_sample' else
                                         'dawn H-to-TK arrival GPS unverified' if stage=='independent_dawn' and code=='H_to_TK' else ''})
    write('overfitting_analysis.csv',table)
    return table


def sensitivity(raw, models, hashes, baselines):
    original_root, original_runs = prior.ROOT, prior.RUNS
    original_load, original_base = prior.load_models, prior.baseline_durations
    prior.load_models = lambda: (models,hashes)
    prior.baseline_durations = lambda: baselines
    results = []
    try:
        for start_shift, finish_shift in ((0,0),(0,59),(59,0),(30,30),(59,59)):
            scenario = ROOT / 'sensitivity' / f'start{start_shift}_finish{finish_shift}'
            scenario.mkdir(parents=True,exist_ok=True)
            prior.ROOT = scenario
            prior.RUNS = {key:{**run,'start':run['start']+timedelta(seconds=start_shift),
                               'finish':run['finish']+timedelta(seconds=finish_shift)}
                          for key,run in original_runs.items()}
            _, selected = prior.validate(raw)
            snapshots, _ = prior.make_snapshots(selected)
            predictions = prior.predict(snapshots)
            for run_id in RUNS:
                for model_name in MODEL_NAMES:
                    part = [p for p in predictions if p['run_id']==run_id and p['model']==model_name]
                    summary = _errors_from_prediction_rows(part,'live')
                    results.append({'run_id':run_id,'direction':original_runs[run_id]['direction'],
                                    'model':model_name,'start_shift_seconds':start_shift,
                                    'finish_shift_seconds':finish_shift,'samples':summary['samples'],
                                    'live_mae_seconds':summary['sample_mae_seconds']})
    finally:
        prior.ROOT, prior.RUNS = original_root, original_runs
        prior.load_models, prior.baseline_durations = original_load, original_base
    write('label_sensitivity.csv',results)
    return results


def learning_and_ablation(models):
    """Separate diagnostic fits on old training only; never touches frozen artifacts."""
    from sklearn.base import clone
    learning, ablation = [], []
    for code, variant in VARIANT.items():
        rows = read(TRAIN / f'{variant}.csv')
        groups = sorted({r['run_id'] for r in rows})
        for held_out in groups:
            test = [r for r in rows if r['run_id']==held_out]
            others = [g for g in groups if g!=held_out]
            for train_count in (1,2):
                for chosen in itertools.combinations(others,train_count):
                    used = [r for r in rows if r['run_id'] in chosen]
                    for name in ('random_forest','gradient_boosting'):
                        for setting in (('all',prior.FEATURES),('without_elapsed',tuple(f for f in prior.FEATURES if f!='elapsed_seconds'))):
                            if setting[0]=='without_elapsed' and train_count!=2:
                                continue
                            features=setting[1]
                            estimator=clone(models[(variant,name)])
                            x_train=np.array([[float(r[f]) for f in features] for r in used])
                            y_train=np.array([float(r['remaining_time_seconds']) for r in used])
                            x_test=np.array([[float(r[f]) for f in features] for r in test])
                            y_test=np.array([float(r['remaining_time_seconds']) for r in test])
                            estimator.fit(x_train,y_train)
                            pred=np.maximum(0,estimator.predict(x_test))
                            item={'direction':DIR_TEXT[code],'model':name,'held_out_run':held_out,
                                  'train_runs':','.join(chosen),'train_run_count':train_count,
                                  'features':setting[0], 'test_mae_seconds':float(np.mean(np.abs(pred-y_test)))}
                            if setting[0]=='all': learning.append(item)
                            if train_count==2: ablation.append(item)
    write('learning_curve.csv',learning)
    write('ablation.csv',ablation)
    return learning,ablation


def figures(raw, predictions, metric_rows, table, ticks, learning, models):
    FIG.mkdir(exist_ok=True)
    plt.rcParams.update({'figure.facecolor':'white','axes.facecolor':'white','font.size':9,
                         'savefig.dpi':260})
    colors={'median_duration_baseline':'#6c7a89','random_forest':'#2176ae','gradient_boosting':'#db872b'}
    labels={'median_duration_baseline':'Baseline','random_forest':'Random Forest','gradient_boosting':'Gradient Boosting'}
    def save(fig,name):
        fig.tight_layout()
        fig.savefig(FIG/name,bbox_inches='tight')
        plt.close(fig)

    fig,axes=plt.subplots(2,2,figsize=(13,8))
    for ax,run_id in zip(axes.flat,RUNS):
        base=[p for p in predictions if p['run_id']==run_id and p['model']=='median_duration_baseline']
        x=np.array([float(p['elapsed_seconds'])/60 for p in base])
        ax.plot(x,[float(p['actual_observed_seconds'])/60 for p in base],color='black',label='Aktual',linewidth=2)
        for name in MODEL_NAMES:
            part=[p for p in predictions if p['run_id']==run_id and p['model']==name]
            ax.plot(x,[float(p['predicted_observed_seconds'])/60 for p in part],color=colors[name],label=labels[name],alpha=.85)
        ax.set(title=f'Trip {run_id}: {prior.RUNS[run_id]["direction"]}',xlabel='Menit sejak berangkat',ylabel='Sisa waktu (menit)')
        ax.grid(alpha=.2)
    axes.flat[0].legend(ncol=2,fontsize=8)
    save(fig,'01_actual_vs_predicted.png')

    fig,axes=plt.subplots(1,2,figsize=(13,4),sharey=True)
    stages=('training_in_sample','logo_held_out_run','independent_dawn','independent_evening')
    for ax,direction in zip(axes,DIR_TEXT.values()):
        x=np.arange(len(stages))
        for i,name in enumerate(MODEL_NAMES):
            vals=[next(float(r['equal_run_mae_seconds']) for r in table if r['direction']==direction and r['model']==name and r['clock']=='live' and r['stage']==stage) for stage in stages]
            ax.bar(x+(i-1)*.26,vals,.25,color=colors[name],label=labels[name])
        ax.set_xticks(x,['Training','LOGO','Dini hari','Sore'],rotation=15)
        ax.set(title=direction,ylabel='MAE (detik, rerata per perjalanan)')
        ax.grid(axis='y',alpha=.2)
    axes[0].legend(fontsize=8)
    save(fig,'02_mae_training_logo_independent.png')

    fig,ax=plt.subplots(figsize=(11,4))
    x=np.arange(len(RUNS))
    for i,name in enumerate(MODEL_NAMES):
        vals=[next(r['rmse_seconds'] for r in metric_rows if r['run_id']==run_id and r['model']==name and r['clock']=='live') for run_id in RUNS]
        ax.bar(x+(i-1)*.26,vals,.25,color=colors[name],label=labels[name])
    ax.set_xticks(x,list(RUNS));ax.set(ylabel='RMSE (detik)',title='RMSE live per perjalanan');ax.legend();ax.grid(axis='y',alpha=.2)
    save(fig,'03_rmse_perjalanan.png')

    fig,ax=plt.subplots(figsize=(10,4))
    for name in MODEL_NAMES:
        errors=[float(p['error_live_seconds']) for p in predictions if p['model']==name and float(p['position_age_seconds'])<=60]
        ax.hist(errors,bins=25,alpha=.45,label=labels[name],color=colors[name])
    ax.set(title='Distribusi error ETA live (hanya GPS usia <=60 detik)',xlabel='Prediksi - aktual (detik)',ylabel='Jumlah titik GPS')
    ax.axvline(0,color='black',linewidth=1);ax.legend();save(fig,'04_error_distribution.png')

    fig,axes=plt.subplots(2,2,figsize=(13,8))
    for ax,((code,variant),name) in zip(axes.flat,itertools.product(VARIANT.items(),('random_forest','gradient_boosting'))):
        weights=models[(variant,name)].feature_importances_
        ax.barh(list(prior.FEATURES),weights,color=colors[name]);ax.set(title=f'{DIR_TEXT[code]} - {labels[name]}',xlabel='Importance (penurunan impurity)')
    save(fig,'05_feature_importance.png')

    fig,axes=plt.subplots(1,2,figsize=(12,4),sharey=True)
    for ax,direction in zip(axes,DIR_TEXT.values()):
        for name in ('random_forest','gradient_boosting'):
            x=[1,2]
            y=[statistics.mean(r['test_mae_seconds'] for r in learning if r['direction']==direction and r['model']==name and r['train_run_count']==count) for count in x]
            ax.plot(x,y,marker='o',label=labels[name],color=colors[name])
        ax.set_xticks([1,2]);ax.set(title=direction,xlabel='Jumlah perjalanan training',ylabel='MAE holdout (detik)');ax.grid(alpha=.2)
    axes[0].legend();save(fig,'06_learning_curve_runs.png')

    fig,axes=plt.subplots(1,2,figsize=(11,4),sharey=True)
    for ax,direction in zip(axes,DIR_TEXT.values()):
        part=[r for r in metric_rows if r['direction']==direction and r['clock']=='live']
        vals=[statistics.mean(r['mae_seconds'] for r in part if r['model']==name) for name in MODEL_NAMES]
        ax.bar(list(labels.values()),vals,color=[colors[n] for n in MODEL_NAMES]);ax.set(title=direction,ylabel='MAE live (detik, rerata perjalanan)');ax.tick_params(axis='x',rotation=15)
    save(fig,'07_ai_vs_baseline.png')

    fig,axes=plt.subplots(1,2,figsize=(12,4),sharey=True)
    for ax,direction in zip(axes,DIR_TEXT.values()):
        x=np.arange(3)
        for i,name in enumerate(MODEL_NAMES):
            part=[r for r in metric_rows if r['direction']==direction and r['clock']=='live' and r['model']==name]
            values=[statistics.mean(r[f'within_{sec}s_percent'] for r in part) for sec in (30,60,120)]
            ax.bar(x+(i-1)*.26,values,.25,color=colors[name],label=labels[name])
        ax.set_xticks(x,['±30 dtk','±60 dtk','±120 dtk']);ax.set(title=direction,ylabel='Prediksi dalam toleransi (%)',ylim=(0,100))
    axes[0].legend(fontsize=8);save(fig,'08_tolerance_percent.png')

    fig,axes=plt.subplots(2,2,figsize=(13,7))
    for ax,run_id in zip(axes.flat,RUNS):
        rows=prior.run_rows(raw,prior.RUNS[run_id]);start=prior.RUNS[run_id]['start']
        x=[(r['observed']-start).total_seconds()/60 for r in rows]
        y=[(r['received']-r['observed']).total_seconds() for r in rows]
        ax.scatter(x,y,s=12,color='#2176ae');ax.axhline(30,color='#db872b',linestyle='--',label='30 detik')
        ax.set(title=f'Trip {run_id}',xlabel='Menit sejak berangkat',ylabel='GPS ke server (detik)');ax.grid(alpha=.2)
    axes.flat[0].legend();save(fig,'09_gps_transmission_delay.png')

    fig,axes=plt.subplots(2,2,figsize=(13,6))
    status_colors={'available':'#2d9b77','delayed':'#e0a42c','unavailable':'#bd5551'}
    for ax,run_id in zip(axes.flat,RUNS):
        part=[t for t in ticks if t['run_id']==run_id]
        x=np.arange(len(part))*10/60
        for status in status_colors:
            chosen=[x[i] for i,t in enumerate(part) if t['eta_status']==status]
            ax.scatter(chosen,[1]*len(chosen),marker='s',s=20,color=status_colors[status],label=status)
        ax.set(title=f'Trip {run_id}',xlabel='Menit sejak berangkat',yticks=[]);ax.grid(axis='x',alpha=.2)
    axes.flat[0].legend(ncol=3,fontsize=8);save(fig,'10_live_eta_availability.png')

    fig,ax=plt.subplots(figsize=(8,4));ax.bar(list(RUNS),[(prior.RUNS[r]['finish']-prior.RUNS[r]['start']).total_seconds()/60 for r in RUNS],color='#2176ae')
    ax.set(title='Durasi nominal berdasarkan catatan manual',xlabel='Perjalanan',ylabel='Menit');save(fig,'11_actual_trip_durations.png')

    fig,ax=plt.subplots(figsize=(11,4));x=np.arange(len(RUNS))
    for i,name in enumerate(MODEL_NAMES):
        vals=[next(r['mean_signed_error_seconds'] for r in metric_rows if r['run_id']==run_id and r['model']==name and r['clock']=='live') for run_id in RUNS]
        ax.bar(x+(i-1)*.26,vals,.25,color=colors[name],label=labels[name])
    ax.set_xticks(x,list(RUNS));ax.axhline(0,color='black',linewidth=1);ax.set(title='Bias prediksi live (+ terlambat, - terlalu cepat)',ylabel='Mean signed error (detik)');ax.legend()
    save(fig,'12_prediction_bias.png')


def reports(validation, manual, metric_rows, aggregates, table, sensitivity_rows, learning, ablation, raw_hash):
    lines=['# Independent testing kedua: ETA sore 14 Desember 2026','',
           '## Provenance dan metode','',
           f'- PostgreSQL produksi dibaca **read-only** pada `observed_at` UTC 09:58-11:38 (WIB 16:58-18:38). CSV konteks: {sum(1 for _ in read(RAW))} baris, SHA-256 `{raw_hash}`. Paket yang baru diterima setelah finis tetap berada di ekspor.',
           '- Empat waktu start/finish manual hanya berketelitian menit. Label nominal dipakai untuk angka utama; `label_sensitivity.csv` menguji beberapa kemungkinan detiknya. Ini bukan pembuktian waktu tiba tepat pada detik 00.',
           '- Snapshot memakai fungsi preprocessing yang sama dari eksperimen dini hari: tujuan tetap, Haversine, rolling enam fix, jarak kumulatif dari paket yang tersedia sebelum prediksi, dan urutan delapan fitur sama. `finish` hanya untuk target.',
           '- Model Joblib RF/GB refit dimuat untuk inferensi saja; tidak ada fit/tuning dengan data baru. Baseline median durasi berasal dari perjalanan training lama.',
           '- Evaluasi observed dan live memakai snapshot yang diterima server **sebelum finis** agar perbandingan adil dengan eksperimen pertama. Paket diterima sesudah finis diaudit di CSV mentah, bukan dihitung sebagai prediksi live. Metrik live hanya untuk posisi usia <=60 detik.',
           '- R² adalah koefisien determinasi, bukan persentase accuracy. MAPE mengecualikan target <60 detik agar tidak didominasi pembagian mendekati nol. Unit independen adalah *perjalanan*, bukan setiap titik GPS.',
           '', '## Validasi perjalanan','',
           '| Trip | Arah | GPS/ekspektasi | Lengkap | Gap maks | Boot/berganti | Lag maks | >30 dtk | Segar <=30 dtk | Diterima seusai finis | Duplikat / OOO / invalid | Awal/akhir dari referensi | Kelas |',
           '|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|']
    for v in validation:
        lines.append(f"| {v['run_id']} | {v['direction']} | {v['gps_points_nominal']}/{v['expected_points_at_10s']} | {v['completeness_percent']:.1f}% | {v['max_observed_gap_seconds']:.0f} dtk | {v['boot_ids']}/{v['boot_changes']} | {v['max_receive_lag_seconds']:.1f} dtk | {v['lag_over_30_seconds']} | {v['gps_age_le_30_percent']:.1f}% | {v['received_after_nominal_finish']} | {v['message_id_duplicates']}/{v['out_of_order_count']}/{v['invalid_gps']} | {v['first_origin_distance_m']:.0f}/{v['last_destination_distance_m']:.0f} m | {v['status']} |")
    lines += ['', 'Kelas ditentukan **tanpa melihat prediksi model**: kandidat utama bila start/finish dekat referensi (<=500 m atau GPS pada menit finis mencapai <=100 m), kelengkapan >=70%, gap <=90 detik, dan GPS valid. Yang tidak memenuhi tetap dievaluasi eksploratif, bukan dibuang karena error model. Titik referensi adalah koordinat perencanaan, bukan geofence kedatangan yang diverifikasi fisik.',
              'Keempat perjalanan saat ini **eksploratif** akibat gap GPS 118–279 detik dan kelengkapan 47–69%. Pada trip 2.2 titik terakhir *sebelum* 18:23:00 masih sekitar 1,7 km dari referensi Hajimena, tetapi GPS yang kembali pada 18:23:26–56 mencapai dekat referensi **di dalam menit kedatangan**. Jadi catatan 18:23 masuk akal pada resolusi menit, namun detik sebenarnya tidak diketahui; skor sensitif pada label nominal 18:23:00 dan paket setelahnya tidak dihitung live.',
              'Duplikat `message_id`, sequence duplikat, GPS invalid, dan out-of-order tersedia per trip di `validation_summary.csv`. Pergantian boot adalah bukti sesi perangkat berubah, **bukan** bukti sebab reset tanpa log serial.',
              '', '## Catatan keterlambatan manual vs database','',
              '| Trip | Menit catatan | GPS diamati/ekspektasi | Kekurangan nominal | Gap terpanjang | Lag >30 dtk | Lag maks |',
              '|---|---|---:|---:|---:|---:|---:|']
    for r in manual:
        lines.append(f"| {r['run_id']} | {r['manual_window_wib']} | {r['gps_points_observed']}/{r['expected_10s_points']} | {r['missing_vs_expected']} | {r['max_gap_overlapping_seconds']:.0f} dtk | {r['late_over_30']} | {r['max_lag_seconds']} |")
    lines += ['', 'Rentang manual adalah perkiraan menit kejadian. `17:27-17:27` berarti kejadian dalam menit 17:27, bukan jeda 0 detik. Banyak jendela menunjukkan **kekurangan titik/gap**, bukan paket tersimpan dengan lag >30 detik; database saja tidak membuktikan apakah paket hilang, tertahan di FIFO perangkat, atau belum pernah dihasilkan. Ekspektasi 10 detik adalah nominal, sehingga offset sampling dapat memengaruhi hitungan satu titik.',
              '', '## Metrik pengujian baru per perjalanan','',
              '| Trip | Waktu | Metode | n | MAE dtk | RMSE dtk | R² | MAPE % | Median AE | Bias dtk | <=30 dtk | <=60 dtk | <=120 dtk | ETA live tersedia |',
              '|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    for r in metric_rows:
        r2=f"{r['r2']:.3f}" if isinstance(r['r2'],float) else '—'
        mape=f"{r['mape_percent']:.1f}" if isinstance(r['mape_percent'],float) else '—'
        lines.append(f"| {r['run_id']} | {r['clock']} | {r['model']} | {r['samples']} | {r['mae_seconds']:.1f} | {r['rmse_seconds']:.1f} | {r2} | {mape} | {r['median_absolute_error_seconds']:.1f} | {r['mean_signed_error_seconds']:+.1f} | {r['within_30s_percent']:.1f}% | {r['within_60s_percent']:.1f}% | {r['within_120s_percent']:.1f}% | {r['gps_eta_available_10s_percent']:.1f}% |")
    lines += ['', 'Akurasi prediksi dihitung **hanya saat ETA tersedia**; kolom terakhir adalah persentase tick 10 detik yang punya posisi usia <=60 detik. Nilai ini bukan accuracy. Grafik 10 memperlihatkan periode tanpa ETA. Paket usia >60 dtk tidak menghasilkan ETA live.',
              '', '## Agregasi arah (perjalanan bobot sama)','',
              '| Arah | Metode | Waktu | Scope | Trip | MAE rata-rata trip | MAE berbobot titik |',
              '|---|---|---|---|---:|---:|---:|']
    for a in aggregates:
        lines.append(f"| {a['direction']} | {a['model']} | {a['clock']} | {a['scope']} | {a['runs']} | {a['equal_run_mae_seconds']:.1f} | {a['sample_weighted_mae_seconds']:.1f} |")
    lines += ['', '## Sensitivitas label menit','',
              'Skenario menggeser detik start dan finis dalam menit yang dicatat, lalu membangun ulang snapshot dan inferensi tanpa mengubah artefak. Hasil adalah **rentang sensitivitas**, bukan klaim bahwa salah satu detik benar-benar terjadi.',
              '| Trip | Metode | MAE live minimum–maksimum lintas skenario |', '|---|---|---:|']
    for run_id in RUNS:
        for name in MODEL_NAMES:
            vals=[r['live_mae_seconds'] for r in sensitivity_rows if r['run_id']==run_id and r['model']==name]
            lines.append(f'| {run_id} | {name} | {min(vals):.1f}–{max(vals):.1f} detik |')
    lines += ['', '## Kesimpulan dan tindak lanjut','',
              'RF unggul dari baseline pada rerata dua trip H→TK (40,9 vs 87,6 detik) dan TK→H (88,1 vs 137,0 detik), tetapi **kalah dari baseline pada trip 2.1 dan 2.2**. GB sedikit lebih baik daripada RF pada rerata TK→H sore (82,0 vs 88,1 detik). Karena semua trip sore bersifat eksploratif dan waktu tiba berketelitian menit, hasil ini belum cukup untuk memilih atau mengganti model produksi.',
              'Perbandingan training, LOGO, uji dini hari, dan uji sore ada di `OVERFITTING_AUDIT.md` serta `overfitting_analysis.csv`. Jangan memilih hyperparameter dari uji baru. Pengumpulan berikutnya perlu waktu start/finis berketelitian detik, verifikasi geofence tujuan, dan pengujian pada hari/jam berbeda; catat log jaringan/ACK untuk memisahkan kegagalan model dari keterlambatan SIM800L.',
              '', '## Berkas','',
              '`gps_raw_context_2026-12-14_evening.csv`, `raw_*.csv`, `features.csv`, `predictions.csv`, `validation_summary.csv`, `manual_delay_evidence.csv`, `metrics.csv`, `aggregate_metrics.csv`, `live_availability.csv`, `overfitting_analysis.csv`, `label_sensitivity.csv`, `learning_curve.csv`, `ablation.csv`, `model_hashes_before_after.json`, 12 PNG di `figures/`, dan script ini.',
              '', 'Jalankan ulang: `python backend/experiments/eta_independent_2026-12-14_evening/run_evening.py` memakai `.venv` proyek, setelah CSV mentah tersedia lokal. Tidak mengakses atau menulis database.']
    (ROOT/'report.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')

    audit=['# Audit overfitting ETA (tanpa training ulang model utama)','',
           '## Perbandingan selaras','',
           'Semua angka berikut adalah MAE detik pada paket usia <=60 detik untuk live dan agregasi per perjalanan bobot sama. Training adalah prediksi **in-sample** dari artefak refit dan secara alami optimistis. LOGO memakai perjalanan utuh yang ditahan dari fit fold. Uji independen dini hari dan sore memakai model refit beku yang sama; sore mencakup empat perjalanan, dini hari dua. Karena filter usia <=60 detik ini diterapkan ulang pada semua tahap, sebagian angka dini hari berbeda dari laporan awal yang juga menghitung paket lebih tua (misalnya RF TK→H menjadi 19,8 dtk, bukan 18,0 dtk).',
           '', '| Arah | Metode | Waktu | Training | LOGO | Dini hari | Sore |',
           '|---|---|---|---:|---:|---:|---:|']
    for direction in DIR_TEXT.values():
        for name in MODEL_NAMES:
            for clock in ('observed','live'):
                group=[r for r in table if r['direction']==direction and r['model']==name and r['clock']==clock]
                vals={r['stage']:r['equal_run_mae_seconds'] for r in group}
                audit.append(f"| {direction} | {name} | {clock} | {vals['training_in_sample']:.1f} | {vals['logo_held_out_run']:.1f} | {vals['independent_dawn']:.1f} | {vals['independent_evening']:.1f} |")
    audit += ['', '## Interpretasi','']
    for direction in DIR_TEXT.values():
        for name in ('random_forest','gradient_boosting'):
            group={r['stage']:r for r in table if r['direction']==direction and r['model']==name and r['clock']=='live'}
            gap=group['logo_held_out_run']['equal_run_mae_seconds']-group['training_in_sample']['equal_run_mae_seconds']
            audit.append(f"- {direction}, {name}: gap LOGO - training = {gap:+.1f} detik; MAE sore {group['independent_evening']['equal_run_mae_seconds']:.1f} detik. Gap positif menunjukkan performa pada trip baru lebih lemah daripada pada baris training, tetapi dengan hanya tiga trip training per arah, ini **indikasi**, bukan estimasi overfitting yang presisi.")
    audit += ['', 'Tidak ditemukan penggunaan waktu finis atau titik tujuan yang diambil dari trip testing sebagai fitur. Rolling/cumulative memakai riwayat yang sudah diterima; pembagian berdasarkan trip mencegah baris GPS satu perjalanan bocor ke train dan test. `elapsed_seconds` adalah fitur waktu yang berpotensi menghafal durasi khas rute; ablation terpisah pada data training lama ada di `ablation.csv`. Koordinat lintasan juga dapat bertindak sebagai proksi progres rute; feature importance impurity bukan bukti kausal.',
              'RF pada TK→H memberi importance LOGO rata-rata sekitar 0,244 untuk `elapsed_seconds`, sementara H→TK sekitar 0,002. Dalam ablation eksploratif data training lama, menghilangkan elapsed menurunkan MAE LOGO RF TK→H dari 78,4 ke 61,5 detik; H→TK hampir sama (46,2 vs 46,1). Ini mendukung hipotesis ketergantungan durasi pada arah TK→H, **bukan** izin mengubah model dari uji terbaru.',
              'Learning curve menggunakan clone eksperimen pada data training **lama saja**, dengan 1 atau 2 perjalanan training dan perjalanan lain holdout. Model produksi/refit tidak disentuh dan tidak ada tuning dari uji independen. Dengan tiga trip training per arah, tren kurva tidak cukup untuk menentukan jumlah data optimum.',
              'Keterlambatan SIM800L menurunkan ketersediaan ETA; model hanya bisa dievaluasi live saat posisi sampai sebelum finis dan usia <=60 detik. Perbandingan kualitas model dan kualitas komunikasi harus dipisahkan.',
              'Kesimpulan: gap training-LOGO RF sebesar 26,3 detik (H→TK) dan 56,7 detik (TK→H) serta kekalahan AI dari baseline pada sebagian trip sore merupakan **indikasi overfitting/generalisasi terbatas**. Tidak ada bukti langsung data leakage dari audit fitur dan pemisahan trip. Namun semua empat trip sore punya gap GPS besar dan waktu kedatangan hanya diketahui sampai menit; bukti belum cukup untuk menyatakan overfitting definitif atau menentukan retraining. Pertahankan model sebagai prototipe beku; kumpulkan perjalanan berlabel detik, GPS lebih lengkap, dan kondisi lebih beragam sebelum keputusan retraining.']
    (ROOT/'OVERFITTING_AUDIT.md').write_text('\n'.join(audit)+'\n',encoding='utf-8')


def main():
    if not RAW.exists():
        raise FileNotFoundError(RAW)
    raw_hash=hashlib.sha256(RAW.read_bytes()).hexdigest()
    prior.ROOT,prior.RAW,prior.FIGURES,prior.RUNS=ROOT,RAW,FIG,now_runs()
    raw=prior.load_raw()
    validation,selected=prior.validate(raw)
    classify(validation,raw)
    manual=manual_delay_evidence(raw)
    snapshots,diagnostics=prior.make_snapshots(selected)
    predictions=prior.predict(snapshots)
    ticks=tick_status(prior.availability(selected))
    results=metrics(predictions,ticks)
    aggregates=aggregate(results)
    models,hashes=prior.load_models()
    baselines=prior.baseline_durations()
    analysis=overfitting_table(models,baselines,predictions)
    sensitivity_rows=sensitivity(raw,models,hashes,baselines)
    learning,ablation=learning_and_ablation(models)
    figures(raw,predictions,results,analysis,ticks,learning,models)
    after={name:hashlib.sha256((prior.MODELS/name).read_bytes()).hexdigest() for name in hashes}
    if after!=hashes:
        raise AssertionError('Frozen model artifact changed during evaluation')
    (ROOT/'model_hashes_before_after.json').write_text(json.dumps({'before':hashes,'after':after},indent=2),encoding='utf-8')
    reports(validation,manual,results,aggregates,analysis,sensitivity_rows,learning,ablation,raw_hash)
    print('raw',len(raw),'snapshots',len(snapshots),'predictions',len(predictions),'figures',len(list(FIG.glob('*.png'))))
    for row in validation:
        print(row['run_id'],row['gps_points_nominal'],row['status'],row['max_observed_gap_seconds'])
    for row in aggregates:
        if row['clock']=='live' and row['scope']=='all':
            print(row['direction'],row['model'],'live equal-run MAE',round(row['equal_run_mae_seconds'],1))


if __name__=='__main__':
    main()
