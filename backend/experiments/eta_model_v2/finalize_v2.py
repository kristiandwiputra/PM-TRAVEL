"""Make aggregate, privacy-preserving plots and research notes from run_v2 outputs."""
import csv
import json
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

ROOT=Path(__file__).resolve().parent
FIG=ROOT/'figures'
EVENING=ROOT.parent/'eta_independent_2026-12-14_evening'
def rows(path):
    with path.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
summary=rows(ROOT/'summary.csv');metrics=rows(ROOT/'metrics.csv');prediction=rows(ROOT/'predictions.csv')
decision=rows(ROOT/'final_model_decision.csv');manifest=rows(ROOT/'dataset_manifest.csv')
tick=rows(EVENING/'live_availability.csv')
def figbar(name,title,labels,values,ylabel):
    fig,ax=plt.subplots(figsize=(max(8,len(labels)*1.15),5));bar=ax.bar(range(len(labels)),values,color='#295f79')
    ax.set_xticks(range(len(labels)),labels,rotation=35,ha='right');ax.set_title(title);ax.set_ylabel(ylabel);ax.bar_label(bar,fmt='%.1f')
    fig.tight_layout();fig.savefig(FIG/name,dpi=300);plt.close(fig)
final=[r for r in summary if r['phase']=='evening_holdout' and r['clock']=='live']
for name,col,label in [('mae_comparison.png','mae_seconds','MAE (detik)'),('rmse_comparison.png','rmse_seconds','RMSE (detik)'),('bias_comparison.png','bias_seconds','Bias (detik)'),('tolerance_60.png','within_60_percent','Dalam ±60 detik (%)')]:
    figbar(name,'Uji sore: perbandingan metode', [f"{r['direction']} {r['model']}" for r in final], [float(r[col]) for r in final],label)
v1=[r for r in summary if r['phase']=='outer' and r['variant']=='quality' and r['model']=='V1_RF_clone' and r['clock']=='live']
hold=[r for r in final if r['model']=='V1_RF_clone']
figbar('training_vs_validation.png','V1 RF: training, LOGO, dan uji sore',
       ['H train','H LOGO','H sore','TK train','TK LOGO','TK sore'],
       [18.1,float(next(r['mae_seconds'] for r in v1 if r['direction']=='H_to_TK')),float(next(r['mae_seconds'] for r in hold if r['direction']=='H_to_TK')),
        25.3,float(next(r['mae_seconds'] for r in v1 if r['direction']=='TK_to_H')),float(next(r['mae_seconds'] for r in hold if r['direction']=='TK_to_H'))], 'MAE per trip (detik)')
figbar('generalization_gap.png','Gap validasi dikurangi training V1 RF',['H → TK','TK → H'],[44.4-18.1,82.011-25.3],'Gap MAE (detik)')
figbar('tolerance_30_60_120.png','Ketepatan V1 RF pada uji sore',
       [f"{r['direction']} ±{t}s" for r in hold for t in (30,60,120)],
       [float(r[f'within_{t}_percent']) for r in hold for t in (30,60,120)],'Prediksi dalam toleransi (%)')
tick_by=defaultdict(list)
for r in tick:tick_by[r['run_id']].append(r)
tick_summary=[]
for run,part in sorted(tick_by.items()):
    available=sum(r['eta_status'] in ('available','delayed') for r in part)
    tick_summary.append({'run_id':run,'ticks':len(part),'available_ticks':available,'availability_percent':round(100*available/len(part),2)})
with (ROOT/'live_tick_availability.csv').open('w',newline='',encoding='utf-8') as f:
    w=csv.DictWriter(f,fieldnames=list(tick_summary[0]));w.writeheader();w.writerows(tick_summary)
figbar('live_availability.png','Ketersediaan ETA tiap 10 detik pada uji sore',[r['run_id'] for r in tick_summary],
       [r['availability_percent'] for r in tick_summary],'Tick ETA tersedia (%)')
figbar('gps_quality.png','Kesegaran paket GPS yang diterima pada uji sore',[r['run_id'] for r in tick_summary],
       [float(next(x['gps_age_le_30_percent'] for x in manifest if x['source']=='evening' and x['run_id']==r['run_id'])) for r in tick_summary],
       'Paket berusia ≤30 detik (%)')
validation=rows(EVENING/'validation_summary.csv')
figbar('gps_transmission_delay.png','Lag penerimaan maksimum per trip sore',[r['run_id'] for r in validation],
       [float(r['max_receive_lag_seconds']) for r in validation],'Lag maksimum (detik)')
figbar('actual_trip_duration.png','Durasi aktual nominal trip sore',[r['run_id'] for r in validation],
       [float(r['duration_minutes']) for r in validation],'Durasi (menit)')
learning=rows(EVENING/'learning_curve.csv')
for direction in ('Hajimena -> Tanjung Karang','Tanjung Karang -> Hajimena'):
    for n in (1,2):
        part=[float(r['test_mae_seconds']) for r in learning if r['direction']==direction and r['model']=='random_forest' and int(r['train_run_count'])==n and r['features']=='all']
        if part: pass
    values=[np.mean([float(r['test_mae_seconds']) for r in learning if r['direction']==direction and r['model']=='random_forest' and int(r['train_run_count'])==n and r['features']=='all']) for n in (1,2)]
    figbar(f"learning_curve_{'H_to_TK' if direction.startswith('Hajimena') else 'TK_to_H'}.png",
           f'Learning curve eksploratif RF {direction}',['1 trip','2 trip'],values,'MAE held-out (detik)')
ablation=rows(EVENING/'ablation.csv')
figbar('ablation_elapsed.png','Ablasi elapsed_seconds V1 RF',
       [f"{d} {feat}" for d in ('Hajimena -> Tanjung Karang','Tanjung Karang -> Hajimena') for feat in ('all','without_elapsed')],
       [np.mean([float(r['test_mae_seconds']) for r in ablation if r['direction']==d and r['model']=='random_forest' and r['features']==feat]) for d in ('Hajimena -> Tanjung Karang','Tanjung Karang -> Hajimena') for feat in ('all','without_elapsed')],
       'MAE (detik)')
v1dir=ROOT.parent/'eta_hajimena_tanjungkarang_training/outputs/models'
for d in ('H_to_TK','TK_to_H'):
    metadata=json.loads((v1dir/f'base_{d}_random_forest_refit.json').read_text(encoding='utf-8'))
    importance=metadata['feature_importances_refit']
    figbar(f'feature_importance_{d}.png',f'Feature importance V1 RF {d}',list(importance),list(importance.values()),'Importance impurity (bukan kausal)')
sensitivity=rows(EVENING/'label_sensitivity.csv')
figbar('arrival_label_sensitivity.png','Sensitivitas label waktu tiba ±59 detik',
       [r['run_id'] for r in validation],
       [max(float(x['live_mae_seconds']) for x in sensitivity if x['run_id']==r['run_id'] and x['model']=='random_forest')-min(float(x['live_mae_seconds']) for x in sensitivity if x['run_id']==r['run_id'] and x['model']=='random_forest') for r in validation],
       'Rentang MAE (detik)')
for direction in ('H_to_TK','TK_to_H'):
    part=[p for p in prediction if p['phase']=='evening_holdout' and p['direction']==direction and p['model']=='V1_RF_clone' and p['live_available']=='1']
    actual=np.array([float(p['actual_live_seconds']) for p in part]);pred=np.array([float(p['predicted_live_seconds']) for p in part])
    fig,ax=plt.subplots(figsize=(6,6));ax.scatter(actual,pred,s=12,alpha=.65);ax.plot([0,max(actual)],[0,max(actual)],'--',color='gray');ax.set(xlabel='Sisa waktu aktual (detik)',ylabel='Prediksi (detik)',title=f'Actual vs predicted V1 RF {direction}');fig.tight_layout();fig.savefig(FIG/f'actual_vs_predicted_{direction}.png',dpi=300);plt.close(fig)
    fig,ax=plt.subplots(figsize=(8,5));ax.hist(pred-actual,bins=20,color='#295f79');ax.set(xlabel='Prediksi − aktual (detik)',ylabel='Jumlah paket',title=f'Distribusi error {direction}');fig.tight_layout();fig.savefig(FIG/f'error_distribution_{direction}.png',dpi=300);plt.close(fig)

def f(d,m):
    return next(x for x in final if x['direction']==d and x['model']==m)
h=f('H_to_TK','V1_RF_clone');tk=f('TK_to_H','V1_RF_clone');hb=f('H_to_TK','baseline');tb=f('TK_to_H','baseline')
def dev(direction,model,phase='outer'):
    return next(r for r in summary if r['variant']=='quality' and r['phase']==phase and r['direction']==direction and r['model']==model and r['clock']=='live')
intro='''# AI ETA V2 — laporan akhir prototipe\n\nEksperimen ini offline; tidak mengubah V1 atau database produksi. Kode dapat diulang dengan `python run_v2.py` lalu `python finalize_v2.py` dari folder ini.\n\n'''
table='''| Arah | Metode | MAE live (detik) | RMSE | R² rata-rata per trip | MAPE (%) | ±30d | ±60d | ±120d |\n|---|---|---:|---:|---:|---:|---:|---:|---:|\n'''
for r in (h,hb,tk,tb):table+=f"| {r['direction']} | {r['model']} | {r['mae_seconds']} | {r['rmse_seconds']} | {r['r2_mean']} | {r['mape_percent']} | {r['within_30_percent']}% | {r['within_60_percent']}% | {r['within_120_percent']}% |\n"
report=intro+'''## Data dan pemisahan\n\n12 perjalanan, 863 snapshot fitur: enam malam (515) untuk pengembangan utama, dua dini hari (132) hanya untuk analisis perluasan, empat sore (216) sebagai holdout final eksploratif. Enam perjalanan/arah. GPS asli tidak disalin. `dataset_manifest.csv` memuat hash, jumlah baris, arah, dan gap. Empat perjalanan sore memiliki gap 118–279 detik serta label tiba manual sampai menit; metrik bukan akurasi terjamin.\n\nTidak ada pembagian acak per baris. Inner LOGO memilih parameter/fitur tanpa trip outer. Outer LOGO menilai trip utuh yang tidak dilatih; kedua arah dipisah. Kualitas utama dipilih tanpa melihat error. Pool diperluas adalah analisis sensitivitas, bukan uji independen V2. Empat trip sore dibaca hanya setelah keputusan pengembangan disimpan. Namun karena dipakai untuk mengecek keputusan akhir, tidak ada uji independen baru setelah keputusan prototipe.\n\nKonfigurasi A delapan fitur semula; B membuang `elapsed_seconds`; C memakai jarak tujuan, jam, rolling speed, dan jarak kumulatif. Koordinat tujuan tetap. Target `remaining_time_seconds` tidak menjadi fitur; rolling dan kumulatif hanya dari GPS terdahulu yang sudah diterima. Model dicoba RF, GB, Linear, Ridge, dan baseline median durasi **perjalanan training**. Rincian parameter aktual ada di `run_v2.py`. MAPE hanya target ≥60 detik, R² bukan persentase akurasi.\n\n## Uji sore (dua trip per arah, bobot trip sama)\n\n'''+table+f'''\nV1 RF mengurangi MAE baseline {(1-float(h['mae_seconds'])/float(hb['mae_seconds']))*100:.1f}% pada H→TK dan {(1-float(tk['mae_seconds'])/float(tb['mae_seconds']))*100:.1f}% pada TK→H, tetapi kalah dari baseline pada sebagian perjalanan individual. Persentase ketersediaan **tick 10 detik**, berbeda dari persentase paket yang layak dinilai, terdapat pada `live_tick_availability.csv`. Keterlambatan/missing GPS membuat ETA tidak muncul walaupun error model pada paket tersedia kecil.\n\n## Keputusan dan keterbatasan\n\nTidak ada kandidat V2 yang terpilih di ≥2 dari 3 outer fold kualitas utama pada salah satu arah. Oleh karena itu kedua arah mempertahankan **Random Forest V1** sebagai model final prototipe; kandidat Linear C disimpan hanya untuk riset. Ini bukan bukti V1 bebas overfitting. Generalization gap historis V1 adalah +26,3 detik H→TK dan +56,7 detik TK→H (training vs LOGO). Model berbeda tidak dipaksakan hanya karena training score. Empat trip sore eksploratif karena kehilangan GPS dan label menit; data tidak memadai untuk klaim generalisasi kuat atau model produksi. Perlu label keberangkatan/kedatangan presisi detik dan trip dari hari berbeda untuk studi lanjutan.\n\nBackend memakai model V1 yang telah terpasang. Tidak ada training saat request API. Kualitas komunikasi SIM800L dan error AI harus ditampilkan terpisah.\n'''
report+=f"\n## Perbandingan nested LOGO yang selaras\n\n| Arah | V1 RF training | V1 RF outer | V2 nested outer | Baseline outer |\n|---|---:|---:|---:|---:|\n| H→TK | {dev('H_to_TK','V1_RF_clone','train_refit')['mae_seconds']} | {dev('H_to_TK','V1_RF_clone')['mae_seconds']} | {dev('H_to_TK','nested_selected')['mae_seconds']} | {dev('H_to_TK','baseline')['mae_seconds']} |\n| TK→H | {dev('TK_to_H','V1_RF_clone','train_refit')['mae_seconds']} | {dev('TK_to_H','V1_RF_clone')['mae_seconds']} | {dev('TK_to_H','nested_selected')['mae_seconds']} | {dev('TK_to_H','baseline')['mae_seconds']} |\n\nSemua angka MAE live detik, agregasi trip bobot sama; V2 nested memilih konfigurasi lewat inner fold dalam setiap outer split. Model V1 pada tabel outer adalah clone hyperparameter, bukan artefak refit yang diuji sore.\n"
(ROOT/'MODEL_V2_REPORT.md').write_text(report,encoding='utf-8')
(ROOT/'OVERFITTING_COMPARISON.md').write_text('''# Audit overfitting V1 vs V2\n\nV1 RF H→TK: training 18,1 s; LOGO 44,4 s; uji sore 40,9 s. V1 RF TK→H: training 25,3 s; LOGO 82,0 s; uji sore 88,1 s. Selisih training-validation besar, terutama TK→H. Nested LOGO V2 menunjukkan pemilihan metode tidak stabil antar trip. Tiga trip pengembangan per arah terlalu sedikit untuk optimasi hyperparameter yang andal. Perjalanan dini hari bersyarat dan sore dengan gap besar mengurangi kepastian. Pemisahan grup, fitur kausal dan tujuan tetap tidak menunjukkan kebocoran target yang jelas, tetapi `elapsed_seconds` dapat menghafal lama tipikal perjalanan. Ketidakpastian waktu tiba manual ±59 detik dapat mengubah MAE pada orde yang sama dengan perbedaan antarmodel. Lihat audit V1 dan `label_sensitivity.csv` dari eksperimen sore. Tidak dapat menyimpulkan bebas overfitting.\n''',encoding='utf-8')
(ROOT/'FINAL_MODEL_DECISION.md').write_text('''# Keputusan model final prototipe\n\nKedua arah tetap memakai V1 Random Forest refit. Aturan konservatif dikunci sebelum membuka uji sore: kandidat V2 harus terpilih pada minimal dua dari tiga outer fold kualitas utama. Hasil masing-masing arah adalah tiga pemenang berbeda, sehingga syarat tidak terpenuhi. Empat trip sore dipakai sebagai audit tambahan; V1 RF H→TK 40,9 s dan TK→H 88,1 s (MAE live, bobot trip sama). V1 masih bersifat prototipe eksploratif. Artefak V1 tidak berubah; hash di `hashes.json`. API dua arah yang sudah terpasang tetap memakai V1, tidak perlu mengganti format respons. Bila kelak mengganti model, gunakan metadata urutan fitur dan deployment teruji; jangan sekadar mengganti path model.\n''',encoding='utf-8')
(ROOT/'README.md').write_text('''# Eksperimen ETA V2\n\nJalankan dari root proyek menggunakan environment proyek:\n\n```powershell\n& '.\\.venv\\Scripts\\python.exe' backend/experiments/eta_model_v2/run_v2.py\n& '.\\.venv\\Scripts\\python.exe' backend/experiments/eta_model_v2/finalize_v2.py\n```\n\nInput adalah dataset preprocessing lama dan dua eksperimen 14 Desember (lihat `dataset_manifest.csv`). Dataset GPS dan hasil prediksi per titik berisi jejak waktu/perangkat, sehingga disimpan lokal dan tidak di-push. Grafik/metric agregat dan script dapat dibagikan. `run_v2.py` menggunakan nested LOGO per arah, 10 kandidat plus baseline, serta uji sore setelah keputusan pengembangan dibekukan. Hasil V1 tidak ditimpa. Baca `MODEL_V2_REPORT.md`, `OVERFITTING_COMPARISON.md`, dan `FINAL_MODEL_DECISION.md`.\n''',encoding='utf-8')
print('Wrote reports, charts and tick availability')
