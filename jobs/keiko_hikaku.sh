#!/bin/bash
# 比べの探索（その 3 の下書き 3 節）の、通しの稽古（2026-12-13。探索のプログラムの役）。
# 何のためか: 本番の探索の後に回す「選択肢だけを除いて探し直した作戦」の台本が、版 0.7 で最後まで通るかと、
# 切り替えの違う島を、最後の選びが混ぜないか（島を集める時に「切り替えが違う」で外すか）を、前の版のモデルの上で見る。
# 中身: 切り替え「最初の手順書と同じ種類だけにする」を入れた形の決めで、出発点の確かめ → 島 4 本（1 時間）→ 最後の選び →
#   見積もり。続けて、混ぜない確かめ ＝ 通しの稽古（ジョブ 218684）の島 4 本と、この島 4 本を合わせて、
#   (ア) 切り替え無しの形の決めで最後の選び、(イ) 切り替えありの形の決めで最後の選び（どちらも、外した島の数だけを見る）。
# 218684 が終わってから始める（qsub -W depend=afterany:218684）。大きさ: 1 NUMA・walltime 01:45:00。
#PBS -q t1-share
#PBS -l select=1:nnumas=1
#PBS -l walltime=01:45:00
#PBS -W group_list=ag93708
#PBS -j oe
#PBS -o /data/a992211/hpat2/logs/search_v2/shiken_20261213/job_keiko_hikaku.log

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
GYO0="$B/tansaku/an/gyo_v2_shiken_hei_2026-12-11.json"
GYO="$B/tansaku/an/gyo_v2_kirikae_shurui_2026-12-13.json"
K0=$B/shiken_20261213/keiko
OUT=$B/shiken_20261213/keiko_hikaku
H="--model $MODEL --model-root $M --kyotsu $KYOTSU --jk $JK --settei $ST --workers 47"
mkdir -p "$OUT"
echo "始め $(date '+%F %T')"
kiroku() { echo "$1	終わりの値 $2" | tee -a "$OUT/kaisu.log"; }

$PY "$S/hajime.py" $H --gyo "$GYO" --seed 1 --n 8 --waku-shurui 最初のポケモン --out "$OUT/hajime" > "$OUT/0-3_hajime.stdout" 2>&1
kiroku 0-3_hajime $?
pids=""
for SEED in 1 2 3 4; do
  $PY "$S/shima.py" $H --gyo "$GYO" --workers 11 --hours 1 --seed "$SEED" \
    --waku "最初のポケモン:$((SEED - 1))" --jiten 0.5,1 --jiten-made 1 --shokai \
    --out "$OUT/shima_$SEED" > "$OUT/shima_${SEED}.stdout" 2>&1 &
  eval "pid_$SEED=$!"
  pids="$pids $SEED"
done
for SEED in $pids; do eval "wait \$pid_$SEED"; kiroku "shima_$SEED" $?; done
SHIMA="$OUT/shima_1 $OUT/shima_2 $OUT/shima_3 $OUT/shima_4"
$PY "$S/saigo.py" $H --gyo "$GYO" --seed 1000 --n 2000 --mikan-max 0.01 --koeta-toki saisho \
  --shima $SHIMA --out "$OUT/saigo" > "$OUT/3_saigo.stdout" 2>&1
rc=$?; kiroku 3_saigo $rc
if [ "$rc" -eq 0 ]; then
  $PY "$S/mitsumori.py" $H --gyo "$GYO" --seed 2000 --n 2000 --saigo "$OUT/saigo" --out "$OUT/mitsumori" > "$OUT/5_mitsumori.stdout" 2>&1
  kiroku 5_mitsumori $?
fi
# 混ぜない確かめ（外した島の数だけを見る。本数は少なく）
MAZE="$K0/shima_1 $K0/shima_2 $K0/shima_3 $K0/shima_4 $SHIMA"
$PY "$S/saigo.py" $H --gyo "$GYO0" --seed 1000 --n 200 --mikan-max 0.01 --koeta-toki saisho \
  --shima $MAZE --out "$OUT/maze_a" > "$OUT/maze_a.stdout" 2>&1
kiroku maze_a $?
$PY "$S/saigo.py" $H --gyo "$GYO" --seed 1000 --n 200 --mikan-max 0.01 --koeta-toki saisho \
  --shima $MAZE --out "$OUT/maze_i" > "$OUT/maze_i.stdout" 2>&1
kiroku maze_i $?
echo "終わり $(date '+%F %T')"
exit 0
