#!/bin/bash
# 探索の版 0.7（下書き）の試し（短い）: 前の版のモデル（model_fc18a4d）の上で、
#  (1) 前と同じ形の決めを渡した新しいプログラムが、封じた版 0.6.3 と同じ探索をするか（同じ種・同じ巡の数で、採った表の指紋・
#      巡・模擬の本数・入れ替えた数が同じか）。種 1 と 2（最初のポケモンの位置 0 と 1）。
#  (2) 比べの切り替え 4 つを全部入れた形の決め（名前は未定のまま。未定を許す）で、新しいプログラムが止まらずに回るか。
# 大きさ: 1 NUMA・walltime 1 時間（島 4 本 × 働き手 11 を同時に。巡の上限 40）。
#PBS -q t1-share
#PBS -l select=1:nnumas=1
#PBS -l walltime=01:00:00
#PBS -W group_list=ag93708
#PBS -j oe
#PBS -o /data/a992211/hpat2/logs/search_v2/shiken_20261210/job_hikaku.log

set -u
B=/data/a992211/hpat2/logs/search_v2
P0=/data/a992211/hpat2/logs/tansaku_20261206                    # 封じた版 0.6.3 の写し（tansaku/）と約束（api/）の親
Y0=/data/a992211/hpat2/logs/tansaku_20261206                    # 前の版を回す時の約束（前と同じ）
Y1=/data/a992211/hpat2/logs/search_v2/yakusoku                  # 新しい版を回す時の約束（同じ中身。古い tansaku/ が並ばない置き場）
M=/data/a992211/hpat2/logs/tansaku_20261206/model_fc18a4d
KYOTSU=/data/a992211/hpat2/logs/search/umeta/kyotsu.json
JK=/data/a992211/hpat2/logs/search/jk.json
ST="$P0/tansaku/an/settei_honban_an_2026-12-03.json"
GYO_MAE="$P0/tansaku/an/gyo_honban_an_2026-12-03.json"
GYO_KIRIKAE="$B/tansaku/an/gyo_v2_kirikae_shiken_2026-12-10.json"
OUT="$B/shiken_20261210/hikaku"
MODEL=model.bdsp:BDSPModel
MJ=40

export PYTHONIOENCODING=utf-8
PY="python3 -X utf8 -B"
mkdir -p "$OUT"
echo "始め $(date '+%F %T')"
run() {   # $1 名前 $2 プログラムの親 $3 形の決め $4 種 $5 約束の置き場
  TANSAKU_YAKUSOKU="$5" $PY "$2/tansaku/scripts/shima.py" --model "$MODEL" --model-root "$M" --kyotsu "$KYOTSU" --jk "$JK" \
    --settei "$ST" --gyo "$3" --workers 11 --hours 0.9 --seed "$4" --max-jun "$MJ" \
    --waku "最初のポケモン:$(($4 - 1))" --jiten 0.5 --jiten-made 0.9 --shokai \
    --out "$OUT/$1" > "$OUT/$1.stdout" 2>&1
  echo "$1	終わりの値 $?" | tee -a "$OUT/kaisu.log"
}
run mae_1 "$P0" "$GYO_MAE" 1 "$Y0" &
run atarashii_1 "$B" "$GYO_MAE" 1 "$Y1" &
run mae_2 "$P0" "$GYO_MAE" 2 "$Y0" &
run atarashii_2 "$B" "$GYO_MAE" 2 "$Y1" &
wait
run kirikae_1 "$B" "$GYO_KIRIKAE" 1 "$Y1" &
wait
$PY "$B/dougu/shiken_yomu.py" hikaku "$OUT" > "$OUT/hikaku.json" 2>&1
echo "照らし 終わりの値 $?"
echo "終わり $(date '+%F %T')"
exit 0
