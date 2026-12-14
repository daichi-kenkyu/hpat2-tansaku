#!/bin/bash
# 探索の版 0.7（下書き）の試し: 前の版のモデル（最初の手順書を作った固めた写し model_fc18a4d）の上で、島を 4 本並べる。
# 何のためか: 新しいプログラムが本物のモデルで動くことと、19・20・17 が候補になり・入れ替えに使われるか（数だけ）を見る。
# 大きさ: 最初の探索の島のジョブ 1 本（封じた shima_job_shokai_J0.sh）と同じ（1 NUMA・島 4 本・働き手 11・島の時間 7.25・
# walltime 07:45:00）。種と最初のポケモンの固定も、J0 と同じ（種 1〜4、--waku 最初のポケモン:<種 − 1>）。
# 〈〉の所: GYO_NA（甲 か 乙）と、ログの名前。統括の側の物は /data/a992211/hpat2/logs/ の下に直に置く。
#PBS -q t1-share
#PBS -l select=1:nnumas=1
#PBS -l walltime=07:45:00
#PBS -W group_list=ag93708
#PBS -j oe
#PBS -o /data/a992211/hpat2/logs/search_v2/shiken_20261210/job_otsu.log

set -u
GYO_NA=otsu
SEEDS="1 2 3 4"
SHIMA_JIKAN=7.25
JITEN=0.5,1,2,4
B=/data/a992211/hpat2/logs/search_v2
Y=/data/a992211/hpat2/logs/search_v2/yakusoku                   # 約束（api 0.6.0。最初の探索の写しと同じ中身。古い tansaku/ が並ばない置き場。働き手が古い版を読まないため）
M=/data/a992211/hpat2/logs/tansaku_20261206/model_fc18a4d       # 最初の手順書の探索に使ったモデルの固めた写し
KYOTSU=/data/a992211/hpat2/logs/search/umeta/kyotsu.json        # 最初の探索と同じ（2 段目で封じた物）
JK=/data/a992211/hpat2/logs/search/jk.json                      # 同じ
ST="$B/tansaku/an/settei_honban_an_2026-12-03.json"             # 探索の決め（最初の探索と同じ）
GYO="$B/tansaku/an/gyo_v2_shiken_${GYO_NA}_2026-12-10.json"
OUT="$B/shiken_20261210/$GYO_NA"
MODEL=model.bdsp:BDSPModel
export TANSAKU_YAKUSOKU="$Y"
export PYTHONIOENCODING=utf-8
PY="python3 -X utf8 -B"
S="$B/tansaku/scripts"
mkdir -p "$OUT"
echo "始め $(date '+%F %T')"
pids=""
for SEED in $SEEDS; do
  $PY "$S/shima.py" --model "$MODEL" --model-root "$M" --kyotsu "$KYOTSU" --jk "$JK" \
    --settei "$ST" --gyo "$GYO" --workers 11 --hours "$SHIMA_JIKAN" --seed "$SEED" \
    --waku "最初のポケモン:$((SEED - 1))" --jiten "$JITEN" --jiten-made "$SHIMA_JIKAN" --shokai \
    --out "$OUT/shima_$SEED" > "$OUT/shima_${SEED}.stdout" 2>&1 &
  eval "pid_$SEED=$!"
  pids="$pids $SEED"
done
for SEED in $pids; do
  eval "wait \$pid_$SEED"; rc=$?
  echo "種 $SEED	$GYO_NA	終わりの値 $rc" | tee -a "$OUT/kaisu.log"
done
echo "終わり $(date '+%F %T')"
exit 0
