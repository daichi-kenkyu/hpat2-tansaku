#!/bin/bash
# 探索の版 0.7（下書き）の、本番と同じ形の通しの稽古（2026-12-13。探索のプログラムの役）。
# 何のためか: 新しいモデルができた日に、本番の台本をそのまま投げられるように、封じた本番の入口の並び
# （2 段目の honban_iriguchi.sh の 0-3・2〜7）を、版 0.7 と、上限 640 の形の決め（試しの丙）で、前の版のモデルの上で、
# 最後まで通す。値を選ぶ試しではない（形の決めの値は、丙と同じ。結果は、動いたか・件数・終わりの値だけを見る）。
# 本番と違う所（稽古なので小さくした）: 島の時間 1 時間（本番 7.25）・島 4 本（種 1〜4。本番 15）・時点 0.5,1・判定の時点 0.5 時間。
# 大きさ: 1 NUMA・walltime 01:45:00。約束は search_v2/yakusoku（働き手が古い版を読まないため）。
#PBS -q t1-share
#PBS -l select=1:nnumas=1
#PBS -l walltime=01:45:00
#PBS -W group_list=ag93708
#PBS -j oe
#PBS -o /data/a992211/hpat2/logs/search_v2/shiken_20261213/job_keiko.log

set -u
B=/data/a992211/hpat2/logs/search_v2
export TANSAKU_YAKUSOKU=$B/yakusoku
export PYTHONIOENCODING=utf-8
PY="python3 -X utf8 -B"
S="$B/tansaku/scripts"
MODEL=model.bdsp:BDSPModel
M=/data/a992211/hpat2/logs/tansaku_20261206/model_fc18a4d
KYOTSU=/data/a992211/hpat2/logs/search/umeta/kyotsu.json
JK=/data/a992211/hpat2/logs/search/jk.json
ST="$B/tansaku/an/settei_honban_an_2026-12-03.json"
GYO="$B/tansaku/an/gyo_v2_shiken_hei_2026-12-11.json"
OUT=$B/shiken_20261213/keiko
KYOTSU_HIKISU="--model $MODEL --model-root $M --kyotsu $KYOTSU --jk $JK --settei $ST --gyo $GYO --workers 47"
mkdir -p "$OUT"
echo "始め $(date '+%F %T')"
kiroku() { echo "$1	終わりの値 $2" | tee -a "$OUT/kaisu.log"; }

# 0-3 出発点の確かめ
$PY "$S/hajime.py" $KYOTSU_HIKISU --seed 1 --n 8 --waku-shurui 最初のポケモン --out "$OUT/hajime" > "$OUT/0-3_hajime.stdout" 2>&1
kiroku 0-3_hajime $?
if ls "$OUT"/shima_*/tochu.json >/dev/null 2>&1; then echo "前の保存がある。止める"; exit 1; fi

# 1. 島（4 本を並べる。働き手 11）
pids=""
for SEED in 1 2 3 4; do
  $PY "$S/shima.py" $KYOTSU_HIKISU --workers 11 --hours 1 --seed "$SEED" \
    --waku "最初のポケモン:$((SEED - 1))" --jiten 0.5,1 --jiten-made 1 --shokai \
    --out "$OUT/shima_$SEED" > "$OUT/shima_${SEED}.stdout" 2>&1 &
  eval "pid_$SEED=$!"
  pids="$pids $SEED"
done
for SEED in $pids; do eval "wait \$pid_$SEED"; kiroku "shima_$SEED" $?; done
SHIMA="$OUT/shima_1 $OUT/shima_2 $OUT/shima_3 $OUT/shima_4"

# 2. 延ばすかの判定（稽古なので、延ばさない。判定だけ）
$PY "$S/nobasu.py" --shima $SHIMA --saigo-wariai 0.2 --out "$OUT/nobasu_1.json" > "$OUT/2_nobasu.stdout" 2>&1
kiroku 2_nobasu $?
# 3. 最後の選び
$PY "$S/saigo.py" $KYOTSU_HIKISU --seed 1000 --n 2000 --mikan-max 0.01 --koeta-toki saisho \
  --shima $SHIMA --out "$OUT/saigo" > "$OUT/3_saigo.stdout" 2>&1
rc=$?; kiroku 3_saigo $rc
if [ "$rc" -ne 0 ]; then echo "最後の選びが成っていない。後ろへ進まない"; echo "終わり $(date '+%F %T')"; exit 0; fi
# 4. 値を替えた数え直し
$PY "$S/haba.py" $KYOTSU_HIKISU --seed 1000 --n 2000 --mikan-max 0.01 --koeta-toki saisho \
  --shima $SHIMA --out "$OUT/haba" > "$OUT/4_haba.stdout" 2>&1
kiroku 4_haba $?
# 5. 見積もり
$PY "$S/mitsumori.py" $KYOTSU_HIKISU --seed 2000 --n 2000 --saigo "$OUT/saigo" --out "$OUT/mitsumori" > "$OUT/5_mitsumori.stdout" 2>&1
kiroku 5_mitsumori $?
# 6. 時間帯の確かめ
$PY "$S/jikantai.py" $KYOTSU_HIKISU --seed 1000 --n 2000 --saigo "$OUT/saigo" --out "$OUT/jikantai" > "$OUT/6_jikantai.stdout" 2>&1
kiroku 6_jikantai $?
# 7. 途中の作戦の評価（稽古の時点 0.5 時間）
$PY "$S/jiten.py" $KYOTSU_HIKISU --seed 1000 --n 2000 --mikan-max 0.01 --koeta-toki saisho \
  --ichi-jikan 0.5 --shima $SHIMA --out "$OUT/jiten" > "$OUT/7_jiten.stdout" 2>&1
kiroku 7_jiten $?
echo "終わり $(date '+%F %T')"
exit 0
