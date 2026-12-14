#!/bin/bash
# 比べ (b)「最初の探索と同じ探し方に戻す」（その 3 の下書き 3 の 3-5-2）の、通しの稽古（2026-12-13。探索のプログラムの役）。
# 何のためか: 本番の後すぐに回す比べ (b) の台本が、版 0.7 で最後まで通るかを、新しいモデルの前に、前の版のモデルの上で見る。
# あわせて、下書き 3 の 7-2 の手順（プログラムを、このジョブだけの置き場に写して使い、走らせる前と後に指紋を照らす）を稽古する。
# A. 約束 0.7.0（logs/search_v2/yakusoku_v010）と、比べ (b) の形の決め（前の形 ＋ 基本の技を前の形に戻す）で、出発点の確かめ
#    だけ（モデルを move_order ＝ 一覧 で作れるか・止まらないか。前の版のモデルは約束 0.6.0 向けなので、止まることもある。
#    止まっても B へ進む）。
# B. 約束 0.6.0（logs/search_v2/yakusoku）と、(b) から基本の技の切り替えだけを抜いた形の決め（前の形）で、出発点の確かめ →
#    島 4 本（1 時間）→ 最後の選び → 見積もり（前の形の決めで、版 0.7 の本番の台本が回るか）。
# 218821 が終わってから始める（qsub -W depend=afterany:218821）。大きさ: 1 NUMA・walltime 01:45:00。
#PBS -q t1-share
#PBS -l select=1:nnumas=1
#PBS -l walltime=01:45:00
#PBS -W group_list=ag93708
#PBS -j oe
#PBS -o /data/a992211/hpat2/logs/search_v2/shiken_20261213/job_keiko_mae.log

set -u
B=/data/a992211/hpat2/logs/search_v2
OUT=$B/shiken_20261213/keiko_mae
export PYTHONIOENCODING=utf-8
PY="python3 -X utf8 -B"
MODEL=model.bdsp:BDSPModel
M=/data/a992211/hpat2/logs/tansaku_20261206/model_fc18a4d
KYOTSU=/data/a992211/hpat2/logs/search/umeta/kyotsu.json
JK=/data/a992211/hpat2/logs/search/jk.json
mkdir -p "$OUT/prog"
echo "始め $(date '+%F %T')"
kiroku() { echo "$1	終わりの値 $2" | tee -a "$OUT/kaisu.log"; }

# 0. プログラムを、このジョブだけの置き場に写し、指紋の一覧を取る（7-2 の手順の稽古）
cp -rp "$B/tansaku" "$OUT/prog/"
find "$OUT/prog/tansaku" -type f ! -path "*__pycache__*" | LC_ALL=C sort | xargs sha256sum | sed "s|$OUT/prog/||" > "$OUT/prog_mae.sha256"
kiroku 0_utsushi $?
P="$OUT/prog"
S="$P/tansaku/scripts"
ST="$P/tansaku/an/settei_honban_an_2026-12-03.json"

# A. 約束 0.7.0 と比べ (b) の形の決め
GYO_A="$P/tansaku/an/gyo_v2_hikaku_mae_an_2026-12-13.json"
TANSAKU_YAKUSOKU=$B/yakusoku_v010 $PY "$S/hajime.py" --model $MODEL --model-root $M --kyotsu $KYOTSU --jk $JK --settei $ST \
  --gyo "$GYO_A" --workers 47 --seed 1 --n 8 --waku-shurui 最初のポケモン --out "$OUT/A_hajime" > "$OUT/A_hajime.stdout" 2>&1
kiroku A_hajime $?

# B. 約束 0.6.0 と前の形の決め
export TANSAKU_YAKUSOKU=$B/yakusoku
GYO="$P/tansaku/an/gyo_v2_keiko_mae_2026-12-13.json"
H="--model $MODEL --model-root $M --kyotsu $KYOTSU --jk $JK --settei $ST --gyo $GYO --workers 47"
$PY "$S/hajime.py" $H --seed 1 --n 8 --waku-shurui 最初のポケモン --out "$OUT/B_hajime" > "$OUT/B_hajime.stdout" 2>&1
kiroku B_hajime $?
pids=""
for SEED in 1 2 3 4; do
  $PY "$S/shima.py" $H --workers 11 --hours 1 --seed "$SEED" \
    --waku "最初のポケモン:$((SEED - 1))" --jiten 0.5,1 --jiten-made 1 --shokai \
    --out "$OUT/shima_$SEED" > "$OUT/shima_${SEED}.stdout" 2>&1 &
  eval "pid_$SEED=$!"
  pids="$pids $SEED"
done
for SEED in $pids; do eval "wait \$pid_$SEED"; kiroku "shima_$SEED" $?; done
SHIMA="$OUT/shima_1 $OUT/shima_2 $OUT/shima_3 $OUT/shima_4"
$PY "$S/saigo.py" $H --seed 1000 --n 2000 --mikan-max 0.01 --koeta-toki saisho --shima $SHIMA --out "$OUT/saigo" \
  > "$OUT/3_saigo.stdout" 2>&1
rc=$?; kiroku 3_saigo $rc
if [ "$rc" -eq 0 ]; then
  $PY "$S/mitsumori.py" $H --seed 2000 --n 2000 --saigo "$OUT/saigo" --out "$OUT/mitsumori" > "$OUT/5_mitsumori.stdout" 2>&1
  kiroku 5_mitsumori $?
fi

# 9. 走らせた後に、写したプログラムの指紋を照らす（違えば、終わりの値 1 を記録する）
find "$OUT/prog/tansaku" -type f ! -path "*__pycache__*" | LC_ALL=C sort | xargs sha256sum | sed "s|$OUT/prog/||" > "$OUT/prog_ato.sha256"
cmp -s "$OUT/prog_mae.sha256" "$OUT/prog_ato.sha256"
kiroku 9_shimon_onaji $?
echo "終わり $(date '+%F %T')"
exit 0
