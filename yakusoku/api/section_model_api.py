# -*- coding: utf-8 -*-
"""区間のゲームのモデルの約束（インタフェース）。版 0.7.0（0.5.0 からの変更と、0.6.0 からの変更は api/変更.md）。

この区画で作る区間のゲームのモデルは、このファイルの SectionModel に合わせる。
統括は、この約束を通してモデルを動かす（モデルの中身は読まない）。統括は、作戦の表をいろいろに変えて、
モデルを何度も模擬する。だから、同じ入力なら同じ結果になること、速いこと、状態を保存できること、
選択肢を漏れなく挙げること、が要る。このファイルは書き換えない。

0.6.0 の形（0.5.0 との違いの要点）:
- モデルは、選びがある所（決める所）に来るたびに、引数の ask に問う。答えは、作戦の表（Policy）が決める。
  モデルは、作戦の表そのものを受け取らない（先の行を見ない）。表を読むプログラムは、このファイルの Policy だけである。
- 状態は、モデルが中身を決める。約束は、(ア) 同じ状態と同じ乱数なら同じ結果、(イ) 保存して読み戻せる（dump_state・
  load_state）、(ウ) 同じ状態かを比べる鍵（state_key）、の 3 つ。そのために、状態は「素の値の木」（STATE の決まり）にする。
- 乱数は、引数の rng（Streams）から、出来事ごとの流れ（EventStream）を名前で取り、流れの中は「席・用途」で引く。
  流れを作るプログラムは、このファイルの Streams だけである。モデルは、乱数の生成器を自分で作らない。
- 回数と時間は、引数の tally（Tally）に数えさせる。結果（Outcome）は Tally が作る。
- 依存は標準ライブラリだけ（numpy を使わない）。Python 3.9 で動く書き方にする。
- コードの区間の番号 k は 0 から数える（区間 1 は k = 0）。
- モデルは、標準出力・標準エラーに何も書かない。模擬の間は、どこにもファイルを書かない・作らない・消さない。
  例外の文に、模擬の中の値を入れない。
- 自己検査（api/selftest.py）が「形の検査つき」で模擬するときは、問いの口・乱数・数え役が、約束に反した所で
  ContractError を出す（ふつうの模擬では、速さのために、その確かめを省く）。
- この約束（と api/selftest.py が通ること）は、BUILD_SPEC.md の文より優先する。食い違いは export/意見.md に書く。

0.7.0 で足した物（0.6.0 との違いの要点。詳しくは api/変更.md）:
- 「戦闘の手」の技の組の並べ方の切り替え: SectionModel(time_band, move_order)。move_order は MOVE_ORDERS のどれか
  （既定 MOVE_ORDER_DEFAULT ＝ "見込み" ＝ ダメージの見込みの大きい順。"一覧" ＝ 0.6.0 と同じ、技の一覧の順）。
- 技の並びは、1 つの戦闘の中で、相手・場に出ている個体・その個体の技の組の組み合わせごとに、初めて問う時に 1 度だけ
  決めて、状態に入れ、並べ直さない（戦闘が終わったら捨てる）。画面に出ない強さは、平均の値に置いて見込みを計算する。
- 並べ方は、選択肢の順と既定だけを変える。カーソルの回数などの画面の操作の数は、画面の技の一覧の位置で数える。
- 「戦闘の手」は、選択肢が 1 つだけでも問う。
- 通る時を合わせる形の「避ける」の選択肢の名前（末尾が AVOID_TIMED_SUFFIX）と、その並びと、既定から除くこと。
"""
import hashlib
import json
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple, Union

API_VERSION = "0.7.0"

MAX_WIPES = 10                 # 1 回の区間の模擬の中での全滅の回数の上限（達したら途中で終える。Outcome.aborted）
MAX_UNFINISHED_SHARE = 0.01    # 自己検査で、計算を終えなかった模擬（Outcome.unfinished）の割合の上限
# 繰り返しの輪の上限（計算が終わらないことを防ぐ。手順書の冒頭の「既定の一覧」にも、同じ数を書く）。
# 達したら、その輪をそこで終えて先へ進み、Tally.unreached(鍵) で印を残す（途中で終えた、にはしない）。
LOOP_CAPS = {
    "探す": 100,     # 1 つの「探す」での、出会いの回数の上限（選択肢の数 n は、これ以下）
    "鍛える": 100,   # 1 つの「鍛える」での、出会いの回数の上限
    "逃げる": 5,     # 1 つの戦闘での、「逃げる」の失敗の回数の上限（達したら、その戦闘の残りは、「野生」の問いで
                     # 「戦う」を取ったのと同じに進める ＝ ターンごとに「戦闘の手」を問う）
}
# 「鍛える」では、手持ちの並びの 1 番目（先頭）が倒れたら、目標に届いていなくても、その「鍛える」を終えて先へ進み、
# Tally.unreached(鍵) で印を残す（全滅したときも、戻った後に終える）。
# 全滅の後に、同じ「探す」「鍛える」に戻ったときは、それまでに済んだ出会いの数を引いて続ける（数は、状態に入れる）。
NUM_MAX = 9999   # 数で選ぶ選択肢の上限の最大（check_question は、この数で照らす。「探す」は LOOP_CAPS["探す"] まで）

# ---- 名前の形 ------------------------------------------------------------------------------
_KANA_KANJI = "ぁ-ゖァ-ヺー・々一-鿿"
_KANA_KANJI_NO_DOT = "ぁ-ゖァ-ヺー々一-鿿"
VERSION_PATTERN = r"[a-z][a-z0-9]{0,11}(-[0-9]{1,4}){0,2}"        # モデルの版
ID_PATTERN = "[0-9A-Za-z_\\-%s]{1,32}" % _KANA_KANJI               # 経路の区間・イベントの id
OTHER_NAME_PATTERN = "[A-Za-z_\\-%s]{1,20}" % _KANA_KANJI_NO_DOT    # "other:" の後の名前
BAND_NAME_PATTERN = "[%s]{1,10}" % _KANA_KANJI                      # 時刻帯の名前
CUE_PATTERN = r"[^\x00-\x1f\x7f]{1,40}"                             # 目印・合図
FIELD_PATTERN = r"[^\x00-\x1f\x7f-\x9f  /*#]{1,24}"       # 鍵の欄（/・*・# と、改行・行の区切りの字を使わない）
OPTION_PATTERN = r"[^\x00-\x1f\x7f-\x9f  *#]{1,40}"       # 選択肢の名前
ARG_PATTERN = r"[^\x00-\x1f\x7f-\x9f  ]{1,40}"            # 作戦の表の条件の、名前の引数
USE_PATTERN = r"[^\x00-\x1f\x7f/]{1,16}"                            # 乱数の用途の名前
INDIVIDUAL_PATTERN = "個体[1-9][0-9]{0,3}"                          # 個体の名前（「個体<番号>」）
_ID_RE = re.compile(ID_PATTERN)
_FIELD_RE = re.compile(FIELD_PATTERN)
_OPTION_RE = re.compile(OPTION_PATTERN)
_ARG_RE = re.compile(ARG_PATTERN)
_USE_RE = re.compile(USE_PATTERN)
_INDIV_RE = re.compile(INDIVIDUAL_PATTERN)
# 名前が上限（鍵の欄・trace の名前・機会の名前は 24 字）を超えるときの縮め方: 先頭から 22 字に「～」と 1 桁の番号
# （1 から。同じ縮めた形が 2 つ以上あれば、道の表の順に）を付けた 24 字にする。番号が 9 を超えるときは、先頭から 21 字に
# 「～」と 2 桁の番号。

# ---- 数える動作の型（0.5.0 と同じ 25 型。BUILD_SPEC の「数える動作の型」） -------------------------
VOCAB = (
    ("walk_step", "歩行で1マス進んだ"),
    ("run_step", "走行で1マス進んだ"),
    ("other_step", "歩行・走行のほかの手段で1マス進んだ"),
    ("face", "進まずに向きだけが変わった入力"),
    ("transition", "画面が切り替わる移動（建物の出入り、マップの境、階段など）"),
    ("text", "戦闘の外で、文字の箱を1つ送った"),
    ("choice", "選択肢の画面（はい／いいえ など）で、1 つ決めた。会話の中でも、戦闘の中でも。戦闘で行動を選ぶ画面（turn の 4 つと、"
               "技・道具・ポケモンを選ぶ画面）の決定は、choice に数えず、turn のとおり、cursor・confirm に数える"),
    ("name_char", "名前の入力で、文字を1つ選んだ"),
    ("menu_open", "メニューを開いた"),
    ("cursor", "カーソルを1つ動かした"),
    ("confirm", "決定した（文字送りと、choice に数える選択肢を除く）"),
    ("back", "戻った、閉じた"),
    ("battle_wild", "野生のポケモンとの戦闘が始まった"),
    ("battle_trainer", "トレーナーとの戦闘が始まった"),
    ("turn", "戦闘で、1ターンの行動を選んだ"),
    ("battle_text", "戦闘の中のメッセージを1つ送った（送るのに入力が要るもの）"),
    ("battle_text_auto", "戦闘の中のメッセージが、入力なしで1つ進んだ"),
    ("battle_anim", "戦闘の中の演出が1つあった"),
    ("ball", "ボールを投げた"),
    ("level_up", "レベルが上がった"),
    ("learn", "技を覚えるかどうかのやりとりが1回あった"),
    ("evolve", "進化の演出が1回あった"),
    ("battle_end", "戦闘が終わった"),
    ("event", "強制のイベントの演出を1つ通った"),
    ("heal", "回復の施設で回復した"),
)
VOCAB_IDS = tuple(v[0] for v in VOCAB)
EXTRA_PREFIX = "other:"
STEP_TYPE_OF_MODE = {"walk": "walk_step", "run": "run_step", "other": "other_step"}
MOVE_MODES = ("walk", "run", "other")
TIME_LABELS = ("文書", "記憶", "既定", "不明")                 # ゲーム側の時間の根拠の種類（強い順）
STEP_LABELS = ("文書", "図の目安", "記憶", "既定", "不明")     # 標準の歩数の根拠の種類
SEG_END_KINDS = ("画面の切り替え", "目印", "道の分かれ目", "そのほか")
GT_MOVE_SEG, GT_MOVE_OFF, GT_OTHER, GT_TEXT = 0, 1, 2, 3      # ゲーム側の時間の区分
GT_NAMES = ("移動（経路の区間の中）", "移動（経路の区間の外）", "そのほか（画面の切り替え、演出、決まった待ち）",
            "文字が出きるまで（会話の文字の箱、戦闘の中のメッセージ）")
N_GT = 4
_UNKNOWN = TIME_LABELS.index("不明")

# ---- 決める所（問い）: 種類・鍵・選択肢・既定 -------------------------------------------------
# 鍵は「<種類>/<欄>/<欄>…」の文字列。欄の数と意味は種類ごとに決まっている。鍵は、版をまたいで変えない（足すだけ）。
# 欄に書く名前:
#   個体   … 「個体<番号>」。番号は、手に入れる機会ごとに、前もって決める。機会は、最初のポケモン（個体1）と、
#            ポケモンを手に入れうる所と種類の組（捕まえる・人からもらう）。個体2 から、道の表の順に振る（同じ場所の中は、
#            種類の名前の字の順〔文字の符号の順〕）。tag を付けた版で使った番号は変えない（後から足した機会には、それまでの
#            最大の番号の次から振る）。その機会で手に入れなかった通しでは、その番号は欠番。1 つの機会で手に入れるのは
#            1 体まで（手に入れた後は、その場所のその種類に「捕まえる」を挙げず、「探す」の目的にもしない）。
#            進化しても、並びを替えても変わらない。手順書の言葉は、個体1 は「最初のポケモン」、ほかは
#            「<場所> で捕まえた <種類>」（もらうなら「<場所> でもらった <種類>」）で、番号から、そのまま決まる。
#   戦闘   … トレーナーとの戦闘は、いつも「<名前>＠<場所>」（<名前> は画面に出る名前、<場所> は道の表の場所の名前。
#            頁に名前が無ければ、仮の名前）。同じ場所に同じ名前が 2 つ以上あれば、道の表の順に、2 つ目から
#            「<名前>＠<場所>その2」「その3」…。24 字を超えるときは、上の縮め方。
#            野生のポケモンとの戦闘は、どの場所でも「野生」（鍵の欄。乱数の流れの名前は STREAM_KINDS の説明）。
#   相手   … 相手のポケモンの画面の名前（同じ戦闘に同じ名前が 2 体いるときは、出た順に 2 体目から「<名前>その2」…）。
#            相手が一度に 2 体ずつ場に出る戦闘では、場に出ている 2 体の名前を、画面の左から「＋」でつないだ物
#            （「<左の名前>＋<右の名前>」。1 体だけ残ったら、その名前だけ）。「戦闘の手」は、行動を選ぶ個体ごとに 1 回ずつ問う
#            （欄「個体」は、その行動を選ぶ個体）。狙う相手を選ぶ画面が出る技は、狙える相手ごとに、選択肢
#            「技:<技の名前>＞<狙う相手の名前>」（味方を狙うなら「技:<技の名前>＞個体<番号>」。自分の個体でない味方を狙う技は
#            「技:<技の名前>＞味方」）にする。その画面が出ない技は
#            「技:<技の名前>」。並べ方は、技の一覧の上から、同じ技の中では画面の左の相手から（0.6.0 の並べ方。0.7.0 では、
#            モデルを作るときの move_order で選ぶ。"一覧" がこの並べ方、"見込み" はダメージの見込みの大きい順。どちらも、
#            1 つの戦闘の中で、初めて問う時に決めた並びを変えない。下の MOVE_ORDERS の説明）。
#            相手についての画面の量は、画面の左の相手の物（右の相手の量は、名前に「:右」を付ける。例 "相手のHPの色:右"）。
#   並び   … トレーナーとの戦闘の前に問うときは、その戦闘の名前。「鍛える」の前に問うときは、その場所の名前（「鍛える」の
#            鍵の欄と同じ字）。ただし、場所の名前が、どれかの戦闘の名前と同じ字になるときだけ、「並び」の欄の方の末尾に
#            「（場所）」を付ける（「鍛える」の鍵の欄は、場所の名前のまま）。
#   機会   … 「道具を使う」の機会の名前は、「<出会う所の場所の名前>の前」「<トレーナーとの戦闘の名前>の前」
#            「<手に入れた所の名前>の後」「切れた時」の 4 つの形。
#   そのほか（場所・店・品・施設・物・分かれ目・道具・技・項目）… 画面に出る名前か、道の表（export/区間.md）に書いた名前。
# 同じ鍵は、通しの中で何度問うてもよい（全滅の後に同じ所を通り直すときも、同じ鍵で問う）。だから選択肢は、
# くり返しても害の無い形（「n になるまで」）で定める（NUMERIC の説明）。済んで意味の無くなった問い（勝ったトレーナー、
# 拾った物）は、問わない。
#   (名前, 鍵の欄, この版で問うか)
KINDS = (
    ("最初のポケモン", (), True),
    ("始めの選択", ("項目",), False),            # この版では問わない（BUILD_SPEC の「すでに決まっていること」の値で固定）
    ("道", ("分かれ目",), True),
    ("トレーナー", ("戦闘",), True),              # 同じ道の上で、戦う／避ける。道を変える避け方は「道」の枝として挙げる
    ("野生", ("場所", "相手"), True),             # 通る途中の出会い。戦闘に入る前の決め（「探す」「鍛える」の間は問わない）
    ("探す", ("場所",), True),
    ("鍛える", ("場所",), True),                  # 同じ場所では、「探す」→「並び/<場所>」→「鍛える」の順に問う
    ("並び", ("戦闘",), True),                    # 欄は、戦闘の名前（その戦闘の前に問う）か、場所の名前（その場所の「鍛える」の前に問う。上の例外）
    ("戦闘の手", ("戦闘", "相手", "個体"), True),
    ("相手の交代の時", ("戦闘", "相手"), False),  # この版では問わない（その問いが出ない設定で固定）
    ("次に出す", ("戦闘", "相手"), True),
    ("技を覚える", ("個体", "技"), True),
    ("進化", ("個体",), True),
    ("店", ("店", "品"), True),                   # 1 つの店の中は、品の並びの上から順に問う
    ("道具を使う", ("機会", "道具"), True),       # 戦闘の外。機会の名前は、上の 4 つの形（効き目が切れた時の問いは「切れた時」）
    ("回復", ("施設",), True),
    ("拾う", ("物",), True),
)
KIND_NAMES = tuple(k[0] for k in KINDS)
KIND_FIELDS = {k[0]: k[1] for k in KINDS}
KIND_ASKED = {k[0]: k[2] for k in KINDS}
KEY_SEP = "/"
KEY_ANY = "*"   # 作戦の表の行の鍵の末尾に「/*」を書くと、そこから後ろの欄は何でも合う（まとめて指す行）

# 選択肢: 文字列（名前）か、(名前, 上限) の組（数で選ぶ選択肢。NUMERIC）。
# NUMERIC の数 n は 1 以上、上限以下。意味は「n になるまで」（例: 店の「数」＝ 持っている数が n になるまで買う、
# 鍛えるの「レベル」＝ 先頭のレベルが n になるまで、探すの「<種類>」＝ その種類を捕まえるか、出会いが n 回になるまで）。
# モデルは、その時に成り立つ上限だけを返す（刻みは統括が決める）。
# 種類ごとの、決まった名前の選択肢（ほかに、名前を画面の名前から作る選択肢がある。前置きは OPTION_PREFIXES）。
FIXED_OPTIONS = {
    "トレーナー": ("戦う", "避ける"),            # 避け方が複数あるときは「避ける:<避け方の名前>」。通る時を合わせる形は、
                                                #   いつも「避ける:<避け方の名前>（向きを見て）」（AVOID_TIMED_SUFFIX）
    "野生": ("逃げる", "戦う", "捕まえる"),
    "探す": ("探さない",),                      # ＋ (<種類>, 上限)
    "鍛える": ("上げない",),                    # ＋ ("レベル", 上限)
    "並び": ("そのまま",),                      # ＋ 「個体<番号>」（先頭と、選んだ個体を入れ替える）
    "戦闘の手": ("逃げる",),                    # ＋ 「技:<名前>」「入れ替え:個体<番号>」「道具:<名前>」（場に出ている個体に
                                                #   使う）「ボール:<名前>」
    "技を覚える": ("覚えない",),                # ＋ 「忘れる:<技の名前>」
    "進化": ("させる", "止める"),
    "店": ("買わない", "買えるだけ"),           # ＋ ("数", 上限)
    "道具を使う": ("使わない", "使う"),         # 相手を選ぶ道具は「個体<番号>」
    "回復": ("寄らない", "寄る"),
    "拾う": ("拾わない", "拾う"),
}
OPTION_PREFIXES = ("技:", "入れ替え:", "道具:", "ボール:", "忘れる:", "避ける:", "個体")

# ---- 0.7.0: 「戦闘の手」の技の組の並べ方（モデルを作るときに選ぶ。SectionModel の move_order） ----------------
# 変えるのは、「戦闘の手」の選択肢のうち、技の組（「技:<名前>」と「技:<名前>＞<相手>」）の並べ方だけ。入れ替え・道具・
# ボール・逃げるの組と、組の順（技 → 入れ替え → 道具 → ボール → 逃げる）は変えない。「野生」の問いで「捕まえる」を
# 取った戦闘で、ボールを先頭にまとめる決まりも、そのまま。
#   "見込み" … ダメージの見込みの大きい順。同じなら、技の一覧の上から（同じ技の中では、画面の左の相手から）。
#   "一覧"   … 0.6.0 のまま（技の一覧の上から。同じ技の中では、画面の左の相手から）。
# 並びを決める時（技の並び。どちらの並べ方でも）:
#   1. 1 つの戦闘（野生のポケモンとの 1 回の戦闘、トレーナーとの 1 回の戦闘。全滅の後の戦い直しは、別の戦闘）の中で、
#      相手（鍵の欄「相手」）・場に出ている個体（鍵の欄「個体」）・その個体の技の組（覚えている技の名前の集まり）の
#      組み合わせごとに、その組み合わせで初めて「戦闘の手」を問う時に、1 度だけ決める。
#   2. 同じ戦闘の中で、同じ組み合わせに後で問う時は、決めた並びから、PP の残る技を、その順のまま返す（並べ直さない）。
#      技の組が変わったら（戦闘の中で技を覚えた、など）、別の組み合わせとして、変わった後に初めて問う時に決める。
#   3. 決めた並びは、状態に入れる（STATE の決まり。保存して読み戻しても、同じ並びになる）。戦闘が終わったら捨てる。
# ダメージの見込み ＝ その初めて問う時の状態で、その技を、その相手に出したときの、相手の HP の減りの平均（モデルに
# 入れた仕組みで計算し、運に依る所は平均を取る）に、当たる割合を掛けた値。HP を減らさない技は 0。相手の残りの HP で
# 頭打ちにしない。見込みの計算では、乱数を引かない（rng を使わない）。画面に出ない強さ（自分の側も相手も）は、運で
# 決まる量の平均の値に置いて計算する（通しごとの値を使わない。通しごとに並びが入れ替わらないため）。狙う相手を選ぶ技は、
# 狙う相手ごとに 1 つの選択肢として計算する（同じなら、技の一覧の上から、同じ技の中では画面の左の相手から）。
# 並べ方は、問いの選択肢の順と、既定（並びの先頭）だけを変える。カーソルを動かす回数などの画面の操作の数は、画面の
# 技の一覧の中の位置で数え、並べ方で変えない。だから、2 つの並べ方で、同じ答え（選択肢の名前）を返せば、同じ乱数なら、
# 結果（回数・時間・出口の状態・trace）は同じになる。
# 「戦闘の手」は、選択肢が 1 つだけでも問う（PP の残る技が 1 つも無いターンも同じ）。手順書に、出す技の名前を書くため。
# 既定（DEFAULTS["戦闘の手"] ＝ "先頭"）は変えない。だから、既定の技は、"見込み" ではダメージの見込みがいちばん大きい技、
# "一覧" では技の一覧のいちばん上の技になる。
# 約束は、並びが見込みの順かを確かめられない（見込みはモデルの中にしか無い）。自己検査は Q07・Q08・Q09 を当てる（CODES。
# Q09 は、2 つの並べ方で同じ答えを返したときに結果が同じか〔画面の操作の数を並びの位置で数えていないか〕と、戦闘の中で
# 並べ直していないかを見る）。
MOVE_ORDERS = ("見込み", "一覧")
MOVE_ORDER_DEFAULT = "見込み"

# ---- 0.7.0: 通る時を合わせる形の「避ける」 ------------------------------------------------------------------
# 名前は、いつも「避ける:<避け方の名前>（向きを見て）」（1 つだけのときも、この形）。<避け方の名前> は 1 字以上。
# 名前の全体は、今までどおり 40 字まで（OPTION_PATTERN）。ふつうの「避ける」の名前は、この末尾で終わらない。
AVOID_TIMED_SUFFIX = "（向きを見て）"
_AVOID_PREFIX = "避ける:"

# check_question（形の検査）は、種類ごとに、決まった名前・前置き・返す順・数の上限を照らす（BUILD_SPEC の §4.4）:
#   トレーナー ＝「戦う」の後に、ふつうの組（無いか、「避ける」1 つか、「避ける:<名前>」2 つ以上。どれも末尾が
#       AVOID_TIMED_SUFFIX で終わらない）、その後に、通る時を合わせる組（どれも「避ける:」で始まり AVOID_TIMED_SUFFIX で
#       終わる。0 個以上）。2 つの組を合わせて、少なくとも 1 つ。ふつうの組が先。2 つの組の中の並べ方は、どちらも、
#       頁か図の目安から数えた歩数の合計が少ない順（同じなら名前の字の順。歩数の無い避け方が混じれば名前の字の順）
#       （この並べ方は、約束からは確かめられない）。
#   （0.6.0 の字: トレーナー ＝「戦う」の後に「避ける」1 つか「避ける:<名前>」2 つ以上）／野生 ＝「逃げる」「戦う」（「捕まえる」）／
#   探す ＝「探さない」の後に数の選択肢（上限は LOOP_CAPS["探す"] まで）／鍛える ＝「上げない」「レベル」（数）／
#   並び ＝「そのまま」の後に「個体<番号>」／戦闘の手 ＝ 技 → 入れ替え → 道具 → ボール → 逃げる の順（「捕まえる」を
#   取った戦闘では、ボールを先頭にまとめてよい）／次に出す ＝「個体<番号>」／技を覚える ＝「覚えない」の後に「忘れる:<名前>」／
#   進化・回復・拾う ＝ 決まった 2 つ／店 ＝「買わない」「数」（数）「買えるだけ」／道具を使う ＝「使わない」の後に「使う」か
#   「個体<番号>」。最初のポケモン・道 の名前は、画面か道の表の名前（決まった名前は無い）。数の選択肢は、探す・鍛える・店だけ。
# 既定の選択肢（作戦の表に合う行が無いときに取る手）。人は、画面と、手順書に書いた物だけで従える（「戦闘の手」の既定の
# 技は、人がダメージの見込みを計算しないように、手順書の技の順の表に、技の名前で書く。BUILD_SPEC §4.5。表に行の無い
# 組み合わせでは、手順書の既定と、模擬の既定が違いうる）。
#   名前 … その名前の選択肢（必ず選択肢の中にあること）。
#   "先頭" … 選択肢の並びの先頭。モデルは、下の並べ方で選択肢を並べる。
#       最初のポケモン: 選ぶ画面で最初に選ばれている物を先頭に。
#       道: 頁か図の目安から数えた歩数（根拠が「文書」か「図の目安」の標準の歩数）の合計がいちばん少ない枝を先頭に
#           （同じなら、枝の名前の字の順）。その歩数の無い枝が 1 つでも混じる分かれ目では、道の表に書いた枝の順
#           （記憶や既定で埋めた歩数では、並べない。BUILD_SPEC §2.1・§4.4）。
#       戦闘の手: 技を、技の一覧の上から順に（PP の残る技だけ）。その後ろに、入れ替え・道具・ボール・逃げる。
#           （0.7.0: 技の組の並べ方は、モデルを作るときの move_order による。既定の "見込み" では、ダメージの見込みの
#           大きい順。"一覧" では、上の字のとおり、技の一覧の上から。どちらも、その戦闘の中で、初めて問う時に決めた
#           並びから、PP の残る技を、その順のまま返す。MOVE_ORDERS の説明）
#           PP の残る技が 1 つも無いとき、ゲームがどうするかは、戦闘の仕組みとして、頁か印を付けた記憶で決めてモデルに
#           入れる。そのターンも「戦闘の手」を問い（0.7.0: 選択肢が 1 つだけでも問う。0.6.0 では、1 つだけなら問わなくて
#           よかった）、既定は、その時の選択肢の並びの先頭。技の欄で選べる物の名前は「技:<画面に出る名前>」の形。
#           ただし、「野生」の問いで「捕まえる」を取った戦闘では、ボール（道具の一覧でいちばん上の物）を先頭に。
#           「野生」の問いで「逃げる」を取った戦闘では、「戦闘の手」を問わずに逃げる。失敗が LOOP_CAPS に達したら、
#           その戦闘の残りは、「戦う」を取ったのと同じに、ターンごとに「戦闘の手」を問う（Tally.unreached に「野生」の鍵）。
#       次に出す: 残りの個体を、手持ちの並びの順に。
#   "避ける" … 名前が「避ける」で始まる選択肢のうち、並びの先頭（「トレーナー」の問いは、避け方があるときだけ問う）。
#       0.7.0: 名前が「避ける」で始まり、AVOID_TIMED_SUFFIX で終わらない選択肢のうち、並びの先頭。そういう選択肢が
#       無ければ（通る時を合わせる形の「避ける」だけなら）「戦う」。通る時を合わせる形は、既定にしない（取るのは、
#       作戦の表に、その選択肢の行があるときだけ）。
DEFAULTS = {
    "最初のポケモン": "先頭", "始めの選択": "先頭", "道": "先頭", "トレーナー": "避ける", "野生": "逃げる",
    "探す": "探さない", "鍛える": "上げない", "並び": "そのまま", "戦闘の手": "先頭", "相手の交代の時": "先頭",
    "次に出す": "先頭", "技を覚える": "覚えない", "進化": "させる", "店": "買わない", "道具を使う": "使わない",
    "回復": "寄らない", "拾う": "拾わない",
}

# ---- 画面の量（observe と、問いに添える量の語彙）。「量:修飾」の形も使う（例: "道具の数:<名前>"、"個体のレベル:個体2"） ----
# 値の形: int ＝ 0 以上の整数、str ＝ 文字列、names ＝ 文字列の組（tuple）。
# 見る所: いつも ＝ いつもの画面／メニュー ＝ メニューを開いて読む／戦闘 ＝ 戦闘の画面で読める／覚え ＝ 人が数えて覚えている
OBS_KEYS = (
    ("場所", "str", "いつも"),
    ("所持金", "int", "メニュー"),
    ("道具の数", "int", "メニュー"),
    ("手持ちの数", "int", "メニュー"),
    ("手持ちの種類", "names", "メニュー"),       # 手持ちの並びの順
    ("先頭のレベル", "int", "メニュー"),         # 「先頭」は、手持ちの並びの 1 番目（戦闘の中でも、場に出ている個体ではない）
    ("個体の種類", "str", "メニュー"),
    ("個体のレベル", "int", "メニュー"),
    ("個体のHP", "int", "メニュー"),
    ("個体の最大HP", "int", "メニュー"),
    ("個体の状態異常", "str", "メニュー"),       # 無ければ空の文字列
    ("個体の技", "names", "メニュー"),
    ("個体のPP", "int", "メニュー"),             # 修飾は「個体<番号>:<技の名前>」
    ("自分の個体", "str", "戦闘"),               # 場に出ている個体（「個体<番号>」）
    ("自分のHPの色", "str", "戦闘"),             # HP_COLORS のどれか
    ("自分の状態異常", "str", "戦闘"),
    ("相手の名前", "str", "戦闘"),
    ("相手のレベル", "int", "戦闘"),
    ("相手のHPの色", "str", "戦闘"),             # 相手については、画面に出る物だけ（HP は色だけ。数にしない）
    ("相手の状態異常", "str", "戦闘"),
    ("相手が使った技", "names", "戦闘"),         # この戦闘で、相手の今のポケモンが使った技（画面に名前が出たもの）
    ("相手への行動の回数", "int", "覚え"),       # 相手の今のポケモンが場に出てから、自分の側が行動を選んだ回数（自分が替わっても続けて数える）
    ("この相手との全滅の回数", "int", "覚え"),   # この戦闘（同じ鍵の「戦闘」）で、これまでに全滅した回数。
                                                 # 欄「戦闘」に戦闘の名前がある鍵（トレーナー・戦闘の前の並び・戦闘の手・
                                                 # 次に出す）では、その戦闘の回数を返す。欄「戦闘」の無い鍵（「鍛える」の
                                                 # 前の並びを含む）では None を返す
)
# observe(状態) は、見る所が「いつも」「メニュー」の量を、すべて返す（手持ちの個体ごとの「個体の…:個体<番号>」と、
# 覚えている技ごとの「個体のPP:個体<番号>:<技の名前>」を含む）。自己検査は、区間の境目と問いごとに、名前・形・読める時を
# 照らす（P05）: 問いには、最初のポケモンのほかは、量を返す関数を添える。「いつも」「メニュー」の量は、いつも読める。
# 「戦闘」の量と「相手への行動の回数」は、「戦闘の手」では読め、戦闘の外の問い（道・トレーナー・探す・鍛える・並び・店・
# 道具を使う・回復・拾う）では None。「この相手との全滅の回数」は、この区切りに依らず、上の説明のとおり、欄「戦闘」で
# 決まる（トレーナー・戦闘の前の並びでも、その戦闘の回数を返す）。
OBS_NAMES = tuple(o[0] for o in OBS_KEYS)
OBS_TYPE = {o[0]: o[1] for o in OBS_KEYS}
OBS_WHERE = {o[0]: o[2] for o in OBS_KEYS}
HP_COLORS = ("緑", "黄", "赤")
QUAL_SEP = ":"

# ---- 作戦の表の条件の言葉（閉じた一覧。ここに無い言葉は使えない） ----------------------------------
# (言葉, 引数の形〔None・"int"・"name"〕, 読む画面の量)。どれも、画面の量だけで決まる。
CONDITIONS = (
    ("いつも", None, None),
    ("相手への最初の行動", None, "相手への行動の回数"),           # その回数が 0
    ("相手への行動が回目以降", "int", "相手への行動の回数"),      # 引数 n: 回数が n-1 以上（n 回目から後）
    ("自分のHPが赤", None, "自分のHPの色"),
    ("自分のHPが黄以下", None, "自分のHPの色"),
    ("相手のHPが赤", None, "相手のHPの色"),
    ("相手のHPが黄以下", None, "相手のHPの色"),
    ("自分が状態異常", None, "自分の状態異常"),
    ("相手が状態異常", None, "相手の状態異常"),
    ("相手が技を使った", "name", "相手が使った技"),
    ("先頭のレベルが未満", "int", "先頭のレベル"),
    ("手持ちにいる", "name", "手持ちの種類"),
    ("道具を持っている", "name", "道具の数"),
    ("所持金が以上", "int", "所持金"),
    ("この相手に全滅したことがある", None, "この相手との全滅の回数"),
)
COND_WORDS = tuple(c[0] for c in CONDITIONS)
COND_ARG = {c[0]: c[1] for c in CONDITIONS}
COND_OBS = {c[0]: c[2] for c in CONDITIONS}

# ---- 乱数の流れの出来事の種類 ------------------------------------------------------------------
STREAM_KINDS = ("戦闘", "道", "捕まえる", "通し", "そのほか")
#   戦闘 … 1 つの戦闘。席はターンの番号。　道 … 経路の区間を 1 回通る。席は歩数の番号。
#   捕まえる … 捕まえた個体の、画面に出ない強さなど。　通し … 通しの初めに決まる量（名前に、種類の名前を入れない）。
# 流れの名前: トレーナーとの戦闘は、鍵の欄「戦闘」の名前（「<名前>＠<場所>」）。野生のポケモンとの戦闘は「野生＠<場所>」
# （<場所> は、鍵の欄「場所」の名前。「探す」「鍛える」の中の野生の戦闘も同じ）。手前の場所の出会いの数が変わっても、
# 後ろの場所の流れが変わらないため（鍵の欄「戦闘」は「野生」のまま）。道は、経路の区間の id。

# ---- trace（画面の出来事の記録。0.5.0 と同じ語彙。部分の欄は無い） ---------------------------------
BATTLE_ACTORS = ("自分", "相手", "")
BATTLE_MSG_KINDS = (
    "技を使った", "体力が変わった", "効果がばつぐん", "効果がいまひとつ", "効果がない", "急所", "外れた",
    "能力が変わった", "状態異常になった", "状態異常で動けなかった", "ひるんだ", "道具を使った", "倒れた",
    "出てきた", "戻った", "経験を得た", "レベルが上がった", "技を覚えた", "逃げた", "逃げられなかった",
    "捕まえた", "捕まえられなかった", "賞金", "特性", "持ち物", "そのほか",
)
TRACE_SEGMENT, TRACE_SEGMENT_PARTIAL, TRACE_WIPE, TRACE_WIPE_RETURN = "segment", "segment_partial", "wipe", "wipe_return"
TRACE_ASK = "ask"   # 決める所で問うた（ref に鍵、names の「選択肢」に取った選択肢）。trace の中だけの型
TRACE_ONLY_TYPES = (TRACE_SEGMENT, TRACE_SEGMENT_PARTIAL, TRACE_WIPE, TRACE_WIPE_RETURN, TRACE_ASK)
TRACE_NAME_KEYS = ("人物", "ポケモン", "技", "道具", "場所", "選択肢")   # 値は 1〜24 字（「選択肢」だけは、選択肢の名前なので 40 字まで）
TRACE_NUMBER_KEYS = ("レベル", "所持数", "所持金", "自分のHP", "自分の最大HP", "PP", "歩数", "数")
TRACE_NAME_MAX = 24
TRACE_OPTION_MAX = 40
# モデルが names・numbers に渡してよい鍵（「選択肢」は問いの口が、「歩数」「数」は数え役が書く。モデルから受け取ったら O04）
TRACE_MODEL_NAME_KEYS = ("人物", "ポケモン", "技", "道具", "場所")
TRACE_MODEL_NUMBER_KEYS = ("レベル", "所持数", "所持金", "自分のHP", "自分の最大HP", "PP")
# ref は、経路の区間の id か、イベントの id か、空（問いの出来事の鍵は、問いの口が書く）。
BLOCK_KINDS = ("道", "戦闘", "決め", "そのほか")   # 回数の内訳のまとまり（Tally.block）
# まとまりの名前: 道 ＝ 経路の区間の id／戦闘 ＝ 鍵の欄「戦闘」の名前／決め ＝ 鍵（同じ店の品は「店/<店の名前>」）／
# そのほか ＝ イベントの id か、ID_PATTERN の形の名前。Tally.unreached の鍵は、問いの鍵の形（parse_key が通る物）。
# 一覧（catalog）の鍵の末尾の「/*」でまとめてよい欄と、選択肢の名前の末尾の「*」を書ける前置き
CATALOG_ANY_FIELDS = ("相手", "個体", "技")
CATALOG_ANY_PREFIXES = ("技:", "入れ替え:個体", "道具:", "ボール:", "忘れる:", "避ける:", "個体")

# ---- 戦闘の仕組みの一覧（0.5.0 と同じ。番号と名前だけ） -------------------------------------------
BATTLE_MECHANISMS = (
    ("MC01", "体力の減り方の手順"), ("MC02", "減りの幅"), ("MC03", "タイプとその相性"), ("MC04", "技の値"),
    ("MC05", "能力の値の決まり方"), ("MC06", "当たり外れ"), ("MC07", "急所"), ("MC08", "行動の順"),
    ("MC09", "能力の段階の変化と技の追加の効果"), ("MC10", "戦闘の中の状態異常"), ("MC11", "戦闘の外での状態異常の扱い"),
    ("MC12", "相手の手持ち"), ("MC13", "相手の技の選び方"), ("MC14", "相手の道具の使い方"), ("MC15", "特性の効果"),
    ("MC16", "持ち物の効果"), ("MC17", "経験の量と配り方、レベルの上がり方"), ("MC18", "技を覚えること、進化"),
    ("MC19", "賞金"), ("MC20", "トレーナーの視線"), ("MC21", "にげる"), ("MC22", "捕まえる"), ("MC23", "出会い"),
    ("MC24", "戦闘のメッセージの出方"), ("MC25", "設定の前と後の戦闘の流れ"), ("MC26", "通しの初めに決まる隠れた量"),
    ("MC27", "全滅の後の扱い"),
)
# 仕組みの表（export/仕組みの表.csv）の欄と語彙（0.5.0 と同じ）
MECH_FIELDS = {
    "出所": ("文書", "記憶", "既定", "不明"),
    "確信度": ("高", "中", "低", "―"),
    "作品と世代": ("BDSP", "原作DP・Pt", "ほかの世代", "分からない", "―"),
    "変わった疑い": ("あり", "なし", "分からない", "―"),
    "運": ("運に依る", "運に依らない", "分からない"),
    "模擬": ("入れた", "一部だけ入れた", "入れていない"),
}
MECH_COLUMNS = ("番号", "出所", "確信度", "作品と世代", "変わった疑い", "運", "模擬", "支える頁の数", "影響する出力", "試験",
                "関わる型")
MECH_SENS_COLUMNS = ("全滅の割合の変わり方", "行動を選んだ回数の平均の変わり方")
MECH_TYPES_FIELD = "関わる型"
MECH_TYPES_SEP = "・"
# 型の入力の表（export/型の入力.csv）の語彙（0.5.0 と同じ）
INPUT_KINDS = ("要る", "要らない", "混ざる", "分からない")
SHORTEN_KINDS = ("縮む", "縮まない", "分からない")
# 時間の定数の表（spec/時間の定数.csv）の「区分」の欄の語彙 → 区分の番号（「移動」は、経路の区間の中か外かを Tally が分ける）
TIME_GROUPS = {"移動": 0, "そのほか": 2, "文字": 3}

# ---- 問題の符号（自己検査の項目。中身は api/selftest.py） -------------------------------------------
CODES = {
    "D01": "同じ入力で 2 回模擬して、結果か出口の状態が違う",
    "D02": "別のプロセス（文字列のハッシュの種を変えたもの）で、結果が違う（子のプロセスが時間内に終わらなければ、"
           "結果の語は「時間切れ」）",
    "D03": "模擬が、入口の状態を書き換えた",
    "D04": "新しいモデルで、模擬を呼ぶ順を変えるか、通しを 1 本だけ模擬すると、結果が違う",
    "S01": "状態が、素の値の木でない（保存できない形）",
    "S02": "区間の境目で保存して読み戻してつないだ通しと、切らない通しで、結果が違う",
    "Q01": "鍵の形が違う（種類・欄の数・字）",
    "Q02": "選択肢の形が違う（名前の字・重なり・種類ごとの決まった名前と前置きと返す順・数の選択肢の上限）",
    "Q03": "既定の選択肢が、選択肢の中に無い",
    "Q04": "問われた鍵か選択肢が、一覧（catalog）に無い",
    "Q05": "この版で問わない種類を問うた",
    "Q06": "鍵か選択肢の、手順書に書く文（key_text・option_text）が出ない",
    "Q07": "技の組の並べ方（move_order）の、MOVE_ORDERS のどれかの値で、モデルを作れない（作ったモデルの move_order が、"
           "渡した値でない）、または、形の検査つきの通しの模擬が止まる。MOVE_ORDERS に無い値を、約束の誤りとして止めるのも"
           "この符号",
    "Q08": "同じ作戦の表・同じ種で、技の組の並べ方（move_order）の 2 つの値の、通しの最初の「戦闘の手」の問いを比べると、"
           "鍵か、選択肢の集まりか、技の組でない選択肢の並びが違う（違ってよいのは、技の組の並びだけ）。片方にだけ"
           "「戦闘の手」の問いがあるのも、外れ",
    "Q09": "技の組の並べ方（move_order）の \"見込み\" で模擬した通しの答え（選択肢の名前と数）を、\"一覧\" のモデルに、同じ種で"
           "名前で返して模擬すると、問いの鍵か、選択肢の集まりか、技の組でない選択肢の並びが違う（答えの名前が選択肢に無い"
           "問いや、問いの数の違いを含む）か、結果（回数・時間・出口の状態の鍵・届かなかった印など）が違う。または、"
           "\"見込み\" の通しの、同じ戦闘の中の、同じ鍵・同じ技の組の「戦闘の手」の問いどうしで、両方にある技の相対の順が違う"
           "（戦闘の中で並べ直した）",
    "P01": "後ろの決めの行だけを替えたのに、その鍵が初めて問われるより前の出来事が変わった",
    "P02": "問われない鍵の行を足したら、結果が変わった",
    "P03": "でたらめな作戦の表で、模擬が例外で止まった",
    "P04": "問いに添えた画面の量の名前か値の形が、語彙に無い",
    "P05": "画面の量（区間の境目の observe と、問いに添えた量）の名前・形・読める時が、約束に合わない",
    "R01": "モデルが、乱数の生成器・時刻・文字列のハッシュなどを使っている（コードの形の検査）",
    "R02": "乱数の引き方が違う（流れの種類・名前、席・用途・番号の形。同じ流れの同じ席・用途・番号を 2 度引いた）",
    "R03": "種を変えても結果がどれも同じ、または運に依るはずの出来事が、運で変わらない",
    "O01": "回数・時間の形が違う（語彙に無い型、時間の定数の表に無い id、まとまりの種類）",
    "O02": "通った経路の区間の歩数の和が、歩数の型の回数を超える",
    "O03": "全滅・途中で終えた・計算を終えなかった、の数え方が合わない（途中で終える印の後に数えた・状態を返した、"
           "その区間の強制のイベントの表（events(k)）に無いイベント、文字の時間と文字の型の回数）",
    "O04": "trace と結果の回数が合わない、または trace の欄・まとまりの名前・届かなかった印の形が、約束に合わない",
    "E03": "計算を終えなかった模擬の割合が、上限を超えた",
    "W01": "標準出力か標準エラーに書いた",
    "W02": "模擬の間に、ファイルを書いた（書き込みのコード、作業の場所の下で変わったファイル）",
    "C01": "一覧（catalog）の形が違う",
    "C02": "納めた「通しを終えられる作戦の表」で、通しが終わらない",
    "C03": "モデルの形の定数（version・経路の区間の欄・目印と合図・イベント・time_bands・足した型・時間の定数の表の行）が、"
           "約束の形に合わない",
    "T01": "（報告だけ）通しの模擬 1 本の計算の時間",
}


class ContractError(ValueError):
    """約束に反した。符号（CODES の鍵）と、場所だけを持つ（模擬の中の値を持たない）。"""

    def __init__(self, code: str, detail: str = ""):
        super().__init__("%s %s" % (code, detail))
        self.code = code
        self.detail = detail


# =============================================================================================
# 状態（素の値の木）の保存・読み戻し・鍵
# =============================================================================================
# STATE の決まり: 状態は、dict（鍵は str）・list・str・int・bool・None だけでできた木にする（float・tuple・set を使わない）。
# モデルは、simulate に渡された入口の状態を書き換えない（写してから変える）。出口の状態は、新しい木で返す。

def check_state(state: Any, _depth: int = 0) -> None:
    """状態が素の値の木であることを確かめる（違えば ContractError S01）。"""
    if _depth > 32:
        raise ContractError("S01", "深すぎる")
    if state is None or type(state) in (str, int, bool):
        return
    if type(state) is list:
        for v in state:
            check_state(v, _depth + 1)
        return
    if type(state) is dict:
        for key, v in state.items():
            if type(key) is not str:
                raise ContractError("S01", "dict の鍵が str でない")
            check_state(v, _depth + 1)
        return
    raise ContractError("S01", "使えない型")


def dump_state(state: Any) -> bytes:
    """状態を、決まった形の bytes にする（同じ状態なら、どのプロセスでも同じ bytes）。"""
    return json.dumps(state, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def load_state(data: bytes) -> Any:
    return json.loads(data.decode("utf-8"))


def state_key(state: Any) -> str:
    """同じ状態かを比べる鍵（保存した形の SHA-256 の先頭 32 字）。"""
    return hashlib.sha256(dump_state(state)).hexdigest()[:32]


# =============================================================================================
# 乱数: 出来事ごとの流れ（このファイルに 1 つだけ。モデルは、流れを自分で作らない）
# =============================================================================================
class EventStream:
    """1 つの出来事の流れ。中は、席（seat）・用途（use）・番号（i）で引く。同じ席・用途・番号なら、同じ数。

    席は、戦闘ならターンの番号、道なら歩数の番号（0 以上の整数）。用途は、何のために引くかの名前（例: "命中"・"急所"・
    "幅"・"相手の技"・"出会い"）。同じ席で同じ用途を 2 度引くときは、番号 i を変える（例: 自分 0、相手 1）。
    前のターンで引く数が選びで変わっても、後ろの席の数は変わらない。
    """
    __slots__ = ("_key", "_rec", "_name")

    def __init__(self, key: bytes, rec: Optional[set] = None, name: str = ""):
        self._key = key
        self._rec = rec
        self._name = name

    def _bits(self, seat: int, use: str, i: int) -> int:
        if self._rec is not None:
            if type(seat) is not int or type(i) is not int or seat < 0 or i < 0 or type(use) is not str \
                    or not _USE_RE.fullmatch(use):
                raise ContractError("R02", "席・用途・番号の形（席と番号は 0 以上の整数）")
            addr = (self._name, seat, use, i)
            if addr in self._rec:
                raise ContractError("R02", "同じ席を 2 度引いた")
            self._rec.add(addr)
        h = hashlib.blake2b(b"%d/%d/" % (seat, i) + use.encode("utf-8"), key=self._key, digest_size=8)
        return int.from_bytes(h.digest(), "big")

    def u(self, seat: int, use: str, i: int = 0) -> float:
        """0 以上 1 未満の一様な数。"""
        return (self._bits(seat, use, i) >> 11) * (1.0 / 9007199254740992.0)

    def below(self, n: int, seat: int, use: str, i: int = 0) -> int:
        """0 以上 n 未満の整数（n は 1 以上）。"""
        return (self._bits(seat, use, i) * n) >> 64

    def chance(self, num: int, den: int, seat: int, use: str, i: int = 0) -> bool:
        """num/den の割合で真（整数で渡す）。"""
        return ((self._bits(seat, use, i) * den) >> 64) < num

    def pick(self, weights: Sequence[int], seat: int, use: str, i: int = 0) -> int:
        """重み（0 以上の整数の並び。和は 1 以上）で、番号を 1 つ選ぶ。"""
        total = 0
        for w in weights:
            total += w
        x = (self._bits(seat, use, i) * total) >> 64
        for j, w in enumerate(weights):
            x -= w
            if x < 0:
                return j
        return len(weights) - 1


class Streams:
    """1 回の区間の模擬の、乱数の流れの元。統括（と自己検査）が、種・通しの番号・区間の番号から作って渡す。

    モデルは event(種類, 名前) で、出来事ごとの流れを取る。同じ（種類, 名前）を 2 度目に取ると、2 回目の流れになる
    （何回目かは、このクラスが、その区間の模擬の中で数えて、流れの名前に入れる）。だから、全滅の後の再戦や
    戻り道は、前と違う乱数になる。名前には、通った道に依らない物を使う（例: トレーナーとの戦闘は鍵の「戦闘」の名前、
    野生のポケモンとの戦闘は「野生＠<場所>」、道は経路の区間の id。STREAM_KINDS の説明）。
    名前から流れへの写し方は、プロセスに依らない（文字列の hash() を使わない）。
    自己検査のとき（record を渡したとき）は、種類が STREAM_KINDS にあること、名前が改行・制御文字なしの 1 字以上で、
    野生の戦闘の名前が「野生」だけでないこと、席と番号が 0 以上の整数であることを確かめる（違えば R02）。
    """
    __slots__ = ("_root", "_n", "_rec", "_tag")

    def __init__(self, seed: int, run: int, k: int, record: Optional[set] = None):
        self._root = hashlib.blake2b(b"%d/%d/%d" % (seed, run, k), digest_size=32, person=b"sectionmodel060").digest()
        self._n = {}   # type: Dict[Tuple[str, str], int]
        self._rec = record   # 自己検査のときだけ渡す（引いた席を覚えて、2 度引いたら R02 で止める）
        self._tag = "%d/%d/%d/" % (seed, run, k)

    def event(self, kind: str, name: str) -> EventStream:
        if self._rec is not None:
            if kind not in STREAM_KINDS or type(name) is not str or not name \
                    or any(ord(ch) < 32 or 127 <= ord(ch) <= 159 or ch in "  " for ch in name):
                raise ContractError("R02", "流れの種類か名前")
            if kind == "戦闘" and name == "野生":
                raise ContractError("R02", "野生の戦闘の流れの名前に、場所が無い")
        ident = (kind, name)
        c = self._n.get(ident, 0) + 1
        self._n[ident] = c
        full = "%s\x1f%s\x1f%d" % (kind, name, c)
        key = hashlib.blake2b(full.encode("utf-8"), key=self._root, digest_size=32).digest()
        return EventStream(key, self._rec, self._tag + full if self._rec is not None else "")


# =============================================================================================
# 作戦の表と、表を読むプログラム（このファイルに 1 つだけ）
# =============================================================================================
Option = Union[str, Tuple[str, int]]
Row = Tuple[str, str, Any, str, int]   # (鍵〔末尾に /* を書ける〕, 条件の言葉, 条件の引数〔無ければ None〕, 選択肢の名前, 数〔無ければ 0〕)
POLICY_HEADER = "# 作戦の表 api %s" % API_VERSION


def parse_key(key: str) -> Tuple[str, Tuple[str, ...]]:
    """鍵を（種類, 欄の組）に分け、形を確かめる（違えば ContractError Q01）。"""
    parts = key.split(KEY_SEP)
    kind = parts[0]
    if kind not in KIND_FIELDS:
        raise ContractError("Q01", "種類")
    if len(parts) - 1 != len(KIND_FIELDS[kind]):
        raise ContractError("Q01", "欄の数")
    for p in parts[1:]:
        if not _FIELD_RE.fullmatch(p):
            raise ContractError("Q01", "欄の字")
    return kind, tuple(parts[1:])


def default_of(kind: str, options: Sequence[Option]) -> str:
    """その問いの既定の選択肢の名前（DEFAULTS の決まり）。"""
    d = DEFAULTS[kind]
    if d == "先頭":
        o = options[0]
        if type(o) is not str:
            raise ContractError("Q03", "先頭が数の選択肢")
        return o
    if d == "避ける":
        # 0.7.0: 通る時を合わせる形（末尾が AVOID_TIMED_SUFFIX）は、既定にしない。ふつうの「避ける」が無ければ「戦う」
        # （0.6.0 では、「避ける」で始まる選択肢が無いとき Q03 で止めた。いまは「戦う」を返し、それが選択肢に無ければ、
        # check_question が Q03 で止める）。
        for o in options:
            if type(o) is str and o.startswith("避ける") and not o.endswith(AVOID_TIMED_SUFFIX):
                return o
        return "戦う"
    return d


_NUMERIC_KINDS = {"探す": LOOP_CAPS["探す"], "鍛える": NUM_MAX, "店": NUM_MAX}   # 数の選択肢を返せる種類と、上限の最大


def _battle_rank(name: str) -> int:
    """「戦闘の手」の選択肢の、返す順の組（技 0・入れ替え 1・道具 2・ボール 3・逃げる 4。どれでもなければ -1）。"""
    if name == "逃げる":
        return 4
    if name.startswith("入れ替え:"):
        return 1 if _INDIV_RE.fullmatch(name[5:]) else -1
    for pre, rank in (("技:", 0), ("道具:", 2), ("ボール:", 3)):
        if name.startswith(pre):
            return rank if len(name) > len(pre) else -1
    return -1


def _prefixed(names: Sequence[str], pre: str) -> bool:
    return all(n.startswith(pre) and len(n) > len(pre) for n in names)


def _kind_options_ok(kind: str, options: Sequence[Option]) -> bool:
    """種類ごとの、決まった名前・前置き・返す順（BUILD_SPEC の §4.4。FIXED_OPTIONS・OPTION_PREFIXES の説明）。"""
    names = [o if type(o) is str else o[0] for o in options]
    has_num = any(type(o) is not str for o in options)
    if has_num and kind not in _NUMERIC_KINDS:
        return False
    if kind in ("最初のポケモン", "道"):
        return True
    if kind == "トレーナー":
        # 0.7.0: 「戦う」→ ふつうの組（無いか「避ける」1 つか「避ける:<名前>」2 つ以上）→ 通る時を合わせる組（どれも
        # 「避ける:<名前>（向きを見て）」）。2 つの組を合わせて、少なくとも 1 つ（AVOID_TIMED_SUFFIX の説明）。
        rest = names[1:]
        j = 0
        while j < len(rest) and not rest[j].endswith(AVOID_TIMED_SUFFIX):
            j += 1
        plain, timed = rest[:j], rest[j:]
        plain_ok = plain == [] or plain == ["避ける"] or (len(plain) >= 2 and _prefixed(plain, _AVOID_PREFIX))
        timed_ok = all(n.startswith(_AVOID_PREFIX) and n.endswith(AVOID_TIMED_SUFFIX)
                       and len(n) > len(_AVOID_PREFIX) + len(AVOID_TIMED_SUFFIX) for n in timed)
        return names[0] == "戦う" and len(rest) >= 1 and plain_ok and timed_ok
    if kind == "野生":
        return names in (["逃げる", "戦う"], ["逃げる", "戦う", "捕まえる"])
    if kind == "探す":
        return type(options[0]) is str and names[0] == "探さない" and all(type(o) is not str for o in options[1:])
    if kind == "鍛える":
        return len(options) == 2 and options[0] == "上げない" and type(options[1]) is tuple and names[1] == "レベル"
    if kind == "並び":
        return names[0] == "そのまま" and all(type(o) is str and _INDIV_RE.fullmatch(o) for o in options[1:])
    if kind == "戦闘の手":
        ranks = [_battle_rank(n) for n in names]
        if -1 in ranks:
            return False
        i = 0
        while i < len(ranks) and ranks[i] == 3:   # 「捕まえる」を取った戦闘では、ボールを先頭にまとめてよい
            i += 1
        rest = ranks[i:]
        if i and 3 in rest:
            return False
        return all(a <= b for a, b in zip(rest, rest[1:]))
    if kind == "次に出す":
        return all(_INDIV_RE.fullmatch(n) for n in names)
    if kind == "技を覚える":
        return names[0] == "覚えない" and _prefixed(names[1:], "忘れる:")
    if kind == "進化":
        return names == ["させる", "止める"]
    if kind == "店":
        return (len(options) == 3 and options[0] == "買わない" and type(options[1]) is tuple and names[1] == "数"
                and options[2] == "買えるだけ")
    if kind == "道具を使う":
        rest = names[1:]
        return names[0] == "使わない" and (rest == ["使う"] or all(_INDIV_RE.fullmatch(n) for n in rest))
    if kind == "回復":
        return names == ["寄らない", "寄る"]
    if kind == "拾う":
        return names == ["拾わない", "拾う"]
    return True


def check_question(key: str, options: Sequence[Option]) -> str:
    """問いの形を確かめる（Q01〜Q03・Q05）。種類を返す。

    Q02 は、名前の字・重なり・数の上限（1 以上、NUM_MAX 以下。「探す」は LOOP_CAPS["探す"] 以下）と、種類ごとの
    決まった名前・前置き・返す順（_kind_options_ok）を見る。既定の選択肢が無いときは、Q03 を先に出す。
    """
    kind, _ = parse_key(key)
    if not KIND_ASKED[kind]:
        raise ContractError("Q05", kind)
    if not options:
        raise ContractError("Q02", "選択肢が無い")
    seen = set()
    for o in options:
        if type(o) is str:
            name = o
        elif type(o) is tuple and len(o) == 2 and type(o[0]) is str and type(o[1]) is int:
            name = o[0]
            if not 1 <= o[1] <= _NUMERIC_KINDS.get(kind, NUM_MAX):
                raise ContractError("Q02", "数の上限")
        else:
            raise ContractError("Q02", "選択肢の型")
        if not _OPTION_RE.fullmatch(name) or name in seen:
            raise ContractError("Q02", "名前の字か重なり")
        seen.add(name)
    d = default_of(kind, options)
    if d not in seen:
        raise ContractError("Q03", kind)
    for o in options:
        if type(o) is tuple and o[0] == d:
            raise ContractError("Q03", "既定が数の選択肢")
    if not _kind_options_ok(kind, options):
        raise ContractError("Q02", "種類ごとの決まった名前か、返す順")
    return kind


_COND_TEST = {
    "相手への最初の行動": lambda v, a: v == 0,
    "相手への行動が回目以降": lambda v, a: v >= a - 1,
    "自分のHPが赤": lambda v, a: v == "赤",
    "自分のHPが黄以下": lambda v, a: v != "緑",
    "相手のHPが赤": lambda v, a: v == "赤",
    "相手のHPが黄以下": lambda v, a: v != "緑",
    "自分が状態異常": lambda v, a: v != "",
    "相手が状態異常": lambda v, a: v != "",
    "相手が技を使った": lambda v, a: a in v,
    "先頭のレベルが未満": lambda v, a: v < a,
    "手持ちにいる": lambda v, a: a in v,
    "道具を持っている": lambda v, a: v >= 1,
    "所持金が以上": lambda v, a: v >= a,
    "この相手に全滅したことがある": lambda v, a: v >= 1,
}


def _cond_holds(word: str, arg: Any, obs: Optional[Callable[[str], Any]]) -> bool:
    """条件が合うか。読むのは、問いに添えた画面の量（obs）だけ。その時に読めない量（obs が None を返す）なら、合わない。"""
    if word == "いつも":
        return True
    if obs is None:
        return False
    name = COND_OBS[word]
    if word == "道具を持っている":
        name = name + QUAL_SEP + arg
    v = obs(name)
    if v is None:
        return False
    return _COND_TEST[word](v, arg)


def check_row(row: Row) -> Row:
    """作戦の表の 1 行の形を確かめて、決まった形にして返す。"""
    key, word, arg, option, n = row
    wide = key.endswith(KEY_SEP + KEY_ANY)
    parts = (key[:-2] if wide else key).split(KEY_SEP)
    if parts[0] not in KIND_FIELDS or len(parts) - 1 > len(KIND_FIELDS[parts[0]]):
        raise ContractError("Q01", "行の鍵")
    if (not wide and len(parts) - 1 != len(KIND_FIELDS[parts[0]])) or (wide and len(parts) - 1 >= len(KIND_FIELDS[parts[0]])):
        raise ContractError("Q01", "行の鍵の欄の数")
    for p in parts[1:]:
        if not _FIELD_RE.fullmatch(p):
            raise ContractError("Q01", "行の鍵の欄の字")
    if word not in COND_ARG:
        raise ContractError("P04", "条件の言葉")
    want = COND_ARG[word]
    if (want is None and arg is not None) or (want == "int" and type(arg) is not int) or (want == "name" and type(arg) is not str):
        raise ContractError("P04", "条件の引数")
    if want == "name" and not _ARG_RE.fullmatch(arg):
        raise ContractError("P04", "条件の引数の字（タブ・改行・行の区切りの字を使わない）")
    if type(option) is not str or not _OPTION_RE.fullmatch(option) or type(n) is not int or n < 0:
        raise ContractError("Q02", "行の選択肢")
    return (key, word, arg, option, n)


class Policy:
    """作戦の表。行の並び（上から順に見る）。

    読み方（choose）: その問いの鍵に合う行（鍵が同じ行と、末尾が /* で、そこまでの欄が同じ行）を、表の上から順に見て、
    (1) 行の選択肢が、その時の選択肢の中にあり（数の選択肢は、数が 1 以上・上限以下）、(2) 条件が合う、最初の行に従う。
    そういう行が無ければ、既定の選択肢（default_of）。
    """

    def __init__(self, rows: Sequence[Row] = ()):
        self.rows = tuple(check_row(r) for r in rows)
        self._exact = {}    # type: Dict[str, List[int]]
        self._prefix = {}   # type: Dict[str, List[int]]
        for idx, r in enumerate(self.rows):
            key = r[0]
            if key.endswith(KEY_SEP + KEY_ANY):
                self._prefix.setdefault(key[:-2], []).append(idx)
            else:
                self._exact.setdefault(key, []).append(idx)
        self._cache = {}    # type: Dict[str, Tuple[int, ...]]

    def rows_for(self, key: str) -> Tuple[int, ...]:
        hit = self._cache.get(key)
        if hit is None:
            found = list(self._exact.get(key, ()))
            if self._prefix:
                parts = key.split(KEY_SEP)
                for m in range(1, len(parts)):
                    found.extend(self._prefix.get(KEY_SEP.join(parts[:m]), ()))
                found.sort()
            hit = tuple(found)
            self._cache[key] = hit
        return hit

    def choose(self, key: str, options: Sequence[Option], obs: Optional[Callable[[str], Any]] = None) -> Tuple[str, int, int]:
        """（選択肢の名前, 数〔無ければ 0〕, 従った行の番号〔既定なら -1〕）を返す。"""
        for idx in self.rows_for(key):
            _, word, arg, option, n = self.rows[idx]
            ok = False
            for o in options:
                if o == option:
                    ok = (n == 0)
                    break
                if type(o) is tuple and o[0] == option:
                    ok = (1 <= n <= o[1])
                    break
            if ok and _cond_holds(word, arg, obs):
                return option, n, idx
        return default_of(key.split(KEY_SEP, 1)[0], options), 0, -1


def format_policy(rows: Sequence[Row]) -> str:
    """作戦の表を、文字のファイルの形にする（1 行 ＝ 鍵・条件・選択肢・数 を、タブで区切る）。"""
    out = [POLICY_HEADER]
    for key, word, arg, option, n in rows:
        cond = word if arg is None else "%s%s%s" % (word, QUAL_SEP, arg)
        out.append("\t".join((key, cond, option, str(n) if n else "")))
    return "\n".join(out) + "\n"


def parse_policy(text: str) -> List[Row]:
    rows = []   # type: List[Row]
    for line in text.splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        cells = line.split("\t")
        if len(cells) != 4:
            raise ContractError("Q01", "表の列の数")
        word, sep, raw = cells[1].partition(QUAL_SEP)
        want = COND_ARG.get(word)
        if sep and word in COND_ARG and want is None:
            raise ContractError("Q01", "引数を取らない条件に「:」が付いている")
        try:
            arg = None if want is None else (int(raw) if want == "int" else raw)   # type: Any
            n = int(cells[3]) if cells[3] else 0
        except ValueError:
            raise ContractError("Q01", "表の数の字")
        rows.append(check_row((cells[0], word, arg, cells[2], n)))
    return rows


def policy_digest(rows: Sequence[Row]) -> str:
    """作戦の表の指紋（文字のファイルの形の SHA-256 の先頭 32 字）。頭の行（POLICY_HEADER。約束の版を含む）ごと計算する
    ので、同じ行の表でも、約束の版が違えば指紋が違う（前の版の指紋と照らすときは、前の版の約束で計算する。api/変更.md）。"""
    return hashlib.sha256(format_policy([check_row(r) for r in rows]).encode("utf-8")).hexdigest()[:32]


def rows_by_kind(rows: Sequence[Row]) -> Dict[str, int]:
    """作戦の表の、種類ごとの行の数。"""
    out = {}   # type: Dict[str, int]
    for r in rows:
        kind = r[0].split(KEY_SEP, 1)[0]
        out[kind] = out.get(kind, 0) + 1
    return out


class Asker:
    """モデルに渡す、問いの口。モデルは ask(鍵, 選択肢, 画面の量) を呼び、（選択肢の名前, 数）を受け取る。

    画面の量 obs は、「量の名前を渡すと、その時の値を返す」関数（要らなければ None）。名前は OBS_KEYS の語彙
    （「量:修飾」の形も）。その時に読めない量（戦闘の外での、戦闘の量など）には、None を返す。
    作戦の表の条件は、この関数からだけ値を読む。
    問うた並び（鍵・取った選択肢・数・従った行の番号）は log に残る。
    """
    __slots__ = ("_policy", "log", "_check", "_tally")

    def __init__(self, policy: Policy, check: bool = False, tally: Any = None):
        self._policy = policy
        self.log = []   # type: List[Tuple[str, str, int, int]]
        self._check = check
        self._tally = tally

    def __call__(self, key: str, options: Sequence[Option], obs: Optional[Callable[[str], Any]] = None) -> Tuple[str, int]:
        if self._check:
            check_question(key, options)
            if obs is not None:
                obs = _checked_obs(obs)
        option, n, idx = self._policy.choose(key, options, obs)
        self.log.append((key, option, n, idx))
        t = self._tally
        if t is not None and t.tracing:
            t.events.append(TraceEvent(TRACE_ASK, 1, key, {"選択肢": option}, {"数": n} if n else {}))
        return option, n


def _checked_obs(obs: Callable[[str], Any]) -> Callable[[str], Any]:
    def wrapped(name: str) -> Any:
        base = name.split(QUAL_SEP, 1)[0]
        if base not in OBS_TYPE:
            raise ContractError("P04", "量の名前")
        v = obs(name)
        if v is None:
            return None
        want = OBS_TYPE[base]
        if (want == "int" and (type(v) is not int or v < 0)) or (want == "str" and type(v) is not str) or \
                (want == "names" and (type(v) is not tuple or any(type(x) is not str for x in v))):
            raise ContractError("P04", "量の値の形")
        if base in ("自分のHPの色", "相手のHPの色") and v not in HP_COLORS:
            raise ContractError("P04", "HP の色")
        return v
    return wrapped


# =============================================================================================
# 表（経路の区間・イベント・一覧）と、結果
# =============================================================================================
@dataclass(frozen=True)
class Segment:
    """経路の区間（BUILD_SPEC の「移動」）。"""
    id: str
    start_cue: str
    end_cue: str
    steps: int
    steps_label: str = "不明"
    steps_low: int = -1
    steps_high: int = -1
    encounter_steps: int = 0
    end_kind: str = "目印"
    mode: str = "walk"


@dataclass(frozen=True)
class Event:
    """強制のイベント。"""
    id: str
    cue: str


@dataclass(frozen=True)
class CatalogEntry:
    """通しで出うる鍵と選択肢の、上からの見積もりの 1 行。

    鍵は、問いの鍵そのものか、末尾に「/*」を付けた形（作戦の表の行と同じ。そこから後ろの欄は何でも）。欄の途中に * は書かない。
    「/*」でまとめてよいのは、欄「相手」「個体」「技」だけ（CATALOG_ANY_FIELDS。その欄より前の欄は、すべて名前を書く。
    例: 「野生/<場所>/*」「戦闘の手/<戦闘>/*」「技を覚える/*」は可、「野生/*」「戦闘の手/*」「並び/*」「店/*」は不可）。
    欄をすべて書いた後ろに「/*」を付けた鍵も、不可。
    選択肢の名前は、そのものか、前置き（CATALOG_ANY_PREFIXES）の直後に * を付けた形（例「技:*」「個体*」
    「入れ替え:個体*」。そこから後ろは何でも。「*」だけは不可）。数の選択肢は (名前, 上限の見積もり)。
    区間（section）は、問われうる区間。2 つ以上の区間で問われうるなら -1。
    「関係」（Enable）は、気づいた物だけでよい。その鍵にも、上の「/*」の決まりを当てる。
    """
    key: str
    options: Tuple[Option, ...]
    section: int = -1          # 問われうる区間（決まらなければ -1）


@dataclass(frozen=True)
class Enable:
    """「src の鍵で src の選択肢を取ると、dst の鍵に、dst の選択肢が現れうる」という関係（末尾の * を書いてよい）。"""
    src_key: str
    src_option: str
    dst_key: str
    dst_option: str


@dataclass
class TraceEvent:
    """画面の出来事 1 つ（trace の口でだけ作る）。"""
    type: str
    count: int = 1
    ref: str = ""
    names: Dict[str, str] = field(default_factory=dict)
    numbers: Dict[str, int] = field(default_factory=dict)
    battle: Dict[str, str] = field(default_factory=dict)


@dataclass
class Outcome:
    """1 回の区間の模擬の結果（Tally が作る）。"""
    cnt: Dict[str, int]                      # 型ごとの回数（0 の型は入らない）
    seg_cnt: Dict[str, int]                  # 最後まで通った経路の区間ごとの回数
    event_cnt: Dict[str, int]                # 強制のイベントごとの回数
    game_time: List[float]                   # ゲーム側の時間（秒）。区分（GT_*）ごと
    gt_by_type: Dict[str, float]             # 型ごとのゲーム側の時間の和
    gt_by_label: List[List[float]]           # 区分 × 根拠の種類（TIME_LABELS）ごとの時間の和
    unknown_cnt: Dict[str, int]              # 仮置き（根拠が「不明」の定数）を当てた回数。型ごと
    n_wipes: int
    wipe_streak: int
    aborted: bool                            # 全滅が MAX_WIPES 回に達して、途中で終えた
    unfinished: bool                         # 戦闘のターンの数の上限に達して、計算を終えなかった
    first_wipe_cnt: Optional[Dict[str, int]]
    first_wipe_game_time: Optional[List[float]]
    unreached: List[str]                     # 繰り返しの上限（LOOP_CAPS）に達して、目標に届かなかった決めの鍵
    decisions: List[Tuple[str, str, int, int]]   # 問うた並び: (鍵, 取った選択肢, 数, 従った行の番号〔既定は -1〕)
    blocks: List[Tuple[str, str, Dict[str, int], float]]   # 回数の内訳: (BLOCK_KINDS, 名前, 型ごとの回数, ゲーム側の時間)
    exit_state: Any                          # 出口の状態（aborted か unfinished なら None）
    trace: Optional[List[TraceEvent]] = None


class Tally:
    """回数と時間の数え役。モデルは、起きたことを count などで知らせるだけでよい（和の合わせは、このクラスがする）。

    時間の定数の表（SectionModel.time_table()）は、id → (秒, 根拠の種類の番号, 区分の番号)。id は、型の名前・
    イベントの id・経路の区間の id か、「<id>:<修飾>」。
    """

    def __init__(self, table: Dict[str, Tuple[float, int, int]], tracing: bool = False,
                 count_types: Optional[Sequence[str]] = None):
        self._last = None    # type: Any   # 最後に count した出来事（型, 仮置きの定数を当てたか）。time の数え方に使う
        self._table = table
        self.tracing = tracing
        self.events = [] if tracing else None   # type: Optional[List[TraceEvent]]
        self._types = frozenset(count_types) if count_types is not None else None
        self._blocks = []    # type: List[List[Any]]
        self._cur = None     # type: Any
        self._cnt = None     # type: Any
        self.block("そのほか", "")
        self._gt = [0.0] * N_GT
        self._gtt = {}       # type: Dict[str, float]
        self._gtl = [[0.0] * len(TIME_LABELS) for _ in range(N_GT)]
        self._unk = {}       # type: Dict[str, int]
        self._seg = {}       # type: Dict[str, int]
        self._ev = {}        # type: Dict[str, int]
        self.n_wipes = 0
        self._streak = {}    # type: Dict[str, int]
        self._max_streak = 0
        self._first = None   # type: Any
        self.aborted = False
        self.unfinished = False
        self._unreached = []   # type: List[str]
        self._pend = []      # type: List[Tuple[Any, str, str, int]]

    # ---- まとまり ----
    def block(self, kind: str, ref: str) -> None:
        """回数の内訳のまとまりを替える（kind は BLOCK_KINDS。ref は、経路の区間の id・戦闘の名前・決めの鍵・イベントの id。
        名前の形は BLOCK_KINDS の説明）。"""
        if self._types is not None and kind not in BLOCK_KINDS:
            raise ContractError("O01", "まとまりの種類")
        self._cur = [kind, ref, {}, 0.0]
        self._cnt = self._cur[2]
        self._blocks.append(self._cur)

    # ---- 数える ----
    def count(self, typ: str, n: int = 1, const: Optional[str] = None, off: bool = False,
              ref: str = "", names: Optional[Dict[str, str]] = None, numbers: Optional[Dict[str, int]] = None,
              battle: Optional[Dict[str, str]] = None) -> None:
        """型 typ の出来事が n 回あった。ゲーム側の時間は、定数 const（省けば、型の名前の定数）× n。

        off は、経路の区間の外の歩数（探す・戻る道など）のとき真にする。names・numbers・battle・ref は trace にだけ使う
        （names の鍵は TRACE_MODEL_NAME_KEYS、numbers の鍵は TRACE_MODEL_NUMBER_KEYS だけ。ref は経路の区間の id か
        イベントの id か空）。
        """
        if n <= 0:
            if n < 0:
                raise ContractError("O01", "回数が負")
            return
        if self._types is not None:
            self._alive()
            if typ not in self._types:
                raise ContractError("O01", "語彙に無い型")
        c = self._cnt
        c[typ] = c.get(typ, 0) + n
        try:
            v, li, gi = self._table[typ if const is None else const]
        except KeyError:
            raise ContractError("O01", "時間の定数の表に無い id")
        self._last = (typ, li == _UNKNOWN)
        if li == _UNKNOWN:
            self._unk[typ] = self._unk.get(typ, 0) + n
        elif v:
            if off and gi == GT_MOVE_SEG:
                gi = GT_MOVE_OFF
            dt = v * n
            self._gt[gi] += dt
            self._gtl[gi][li] += dt
            self._gtt[typ] = self._gtt.get(typ, 0.0) + dt
            self._cur[3] += dt
        if self.tracing:
            self.events.append(TraceEvent(typ, n, ref, names or {}, numbers or {}, battle or {}))

    def _alive(self) -> None:
        """形の検査つきのとき: 途中で終える印（wipe が真・stop_unfinished）の後に、数えの口を呼んだら O03。"""
        if self.aborted or self.unfinished:
            raise ContractError("O03", "途中で終える印の後に、数えた")

    def time(self, typ: str, const: str, n: int = 1) -> None:
        """回数を足さずに、型 typ のゲーム側の時間だけを足す（1 つの出来事に、定数を 2 つ当てるとき。直前に count で
        数えた出来事の、2 つ目の定数）。

        1 つの出来事に当てた定数のうち、1 つでも根拠が「不明」なら、その出来事を、型ごとに 1 回だけ unknown_cnt に数える:
        直前の count（同じ型）の定数が「不明」でなく、この定数が「不明」なら、ここで n を数える。直前の count の定数が
        「不明」だったか、同じ出来事にもう「不明」の time を当てていたら、数えない。
        """
        if self._types is not None:
            self._alive()
            if typ not in self._types:
                raise ContractError("O01", "語彙に無い型")
        try:
            v, li, gi = self._table[const]
        except KeyError:
            raise ContractError("O01", "時間の定数の表に無い id")
        if li == _UNKNOWN:
            last = self._last
            if last is None or last[0] != typ or not last[1]:
                self._unk[typ] = self._unk.get(typ, 0) + n
                self._last = (typ, True)
        elif v:
            dt = v * n
            self._gt[gi] += dt
            self._gtl[gi][li] += dt
            self._gtt[typ] = self._gtt.get(typ, 0.0) + dt
            self._cur[3] += dt

    def steps(self, typ: str, n: int, const: Optional[str] = None) -> None:
        """経路の区間の中を n マス進んだ（typ は歩き方の型）。回数は、すぐに数える。時間は、その経路の区間を
        最後まで通ったか（segment_done）、途中で終わったか（segment_partial）が決まった時に、区分を分けて足す。
        経路の区間の外の歩数（探す・戻る道など）は、count(typ, n, off=True) で数える。"""
        if n <= 0:
            return
        if self._types is not None:
            self._alive()
            if typ not in self._types:
                raise ContractError("O01", "語彙に無い型")
        c = self._cnt
        c[typ] = c.get(typ, 0) + n
        self._pend.append((self._cur, typ, typ if const is None else const, n))
        if self.tracing:
            self.events.append(TraceEvent(typ, n))

    def _flush_steps(self, gi: int) -> None:
        for blk, typ, const, n in self._pend:
            try:
                v, li, _ = self._table[const]
            except KeyError:
                raise ContractError("O01", "時間の定数の表に無い id")
            if li == _UNKNOWN:
                self._unk[typ] = self._unk.get(typ, 0) + n
            elif v:
                dt = v * n
                self._gt[gi] += dt
                self._gtl[gi][li] += dt
                self._gtt[typ] = self._gtt.get(typ, 0.0) + dt
                blk[3] += dt
        del self._pend[:]

    def segment_done(self, seg_id: str) -> None:
        """経路の区間を、始まりの目印から終わりの目印まで通った（歩数は、先に steps で数えておく）。"""
        if self._types is not None:
            self._alive()
        self._flush_steps(GT_MOVE_SEG)
        self._seg[seg_id] = self._seg.get(seg_id, 0) + 1
        if self.tracing:
            self.events.append(TraceEvent(TRACE_SEGMENT, 1, seg_id))

    def segment_partial(self, seg_id: str, steps: int) -> None:
        """経路の区間を、途中まで進んで終わった（全滅で）。全滅の時（wipe）より前に呼ぶ。steps は、進んだ歩数。"""
        if self._types is not None:
            self._alive()
        self._flush_steps(GT_MOVE_OFF)
        if self.tracing:
            self.events.append(TraceEvent(TRACE_SEGMENT_PARTIAL, 1, seg_id, {}, {"歩数": steps}))

    def event(self, event_id: str) -> None:
        """強制のイベントを 1 つ通った（型 event に数える。時間の定数の id は、イベントの id）。"""
        self._ev[event_id] = self._ev.get(event_id, 0) + 1
        self.count("event", 1, event_id, ref=event_id)

    # ---- 全滅・途中で終える・届かなかった ----
    def wipe(self, battle: str) -> bool:
        """全滅のメッセージが出始めた時に呼ぶ（そのメッセージの出来事は、この後に数える）。

        battle は、その戦闘の名前（鍵の「戦闘」の欄と同じ）。真が返ったら、全滅が MAX_WIPES 回に達したので、
        モデルは、そこで模擬を終えて None を返す。
        """
        if self._types is not None:
            self._alive()
        self.n_wipes += 1
        s = self._streak.get(battle, 0) + 1
        self._streak[battle] = s
        if s > self._max_streak:
            self._max_streak = s
        if self._first is None:
            self._first = (self._total_cnt(), list(self._gt))
        if self.tracing:
            self.events.append(TraceEvent(TRACE_WIPE))
        if self.n_wipes >= MAX_WIPES:
            self.aborted = True
            return True
        return False

    def wipe_return(self) -> None:
        """全滅した所まで戻った（trace の印）。"""
        if self._types is not None:
            self._alive()
        if self.tracing:
            self.events.append(TraceEvent(TRACE_WIPE_RETURN))

    def won(self, battle: str) -> None:
        """その戦闘に勝った（その相手との全滅の数えを終える）。"""
        self._streak.pop(battle, None)

    def wipes_at(self, battle: str) -> int:
        """その戦闘で、これまでに全滅した回数（画面の量「この相手との全滅の回数」に使う）。"""
        return self._streak.get(battle, 0)

    def stop_unfinished(self) -> None:
        """戦闘のターンの数の上限に達した。モデルは、そこで模擬を終えて None を返す。"""
        self.unfinished = True

    def unreached(self, key: str) -> None:
        """繰り返しの上限（LOOP_CAPS）に達して、目標に届かなかった（模擬は、先へ続ける）。「鍛える」で先頭が倒れて
        終えたときも、ここで印を残す。key は、問いの鍵（parse_key が通る形）。"""
        if self._types is not None:
            self._alive()
        self._unreached.append(key)

    # ---- 結果 ----
    def _total_cnt(self) -> Dict[str, int]:
        total = {}   # type: Dict[str, int]
        for b in self._blocks:
            for typ, n in b[2].items():
                total[typ] = total.get(typ, 0) + n
        return total

    def finish(self, exit_state: Any, decisions: List[Tuple[str, str, int, int]]) -> Outcome:
        """結果を作る。途中で終えた・計算を終えなかったときは、出口の状態を None にする（形の検査つきのときは、その前に、
        モデルが None を返したかを確かめる。返さなければ O03）。"""
        if self._types is not None and (self.aborted or self.unfinished) and exit_state is not None:
            raise ContractError("O03", "途中で終える印の後に、状態を返した")
        if self._pend:
            self._flush_steps(GT_MOVE_OFF)
        stopped = self.aborted or self.unfinished
        first = self._first
        return Outcome(
            cnt=self._total_cnt(), seg_cnt=self._seg, event_cnt=self._ev, game_time=self._gt, gt_by_type=self._gtt,
            gt_by_label=self._gtl, unknown_cnt=self._unk, n_wipes=self.n_wipes, wipe_streak=self._max_streak,
            aborted=self.aborted, unfinished=self.unfinished,
            first_wipe_cnt=None if first is None else first[0],
            first_wipe_game_time=None if first is None else first[1],
            unreached=self._unreached, decisions=decisions,
            blocks=[(b[0], b[1], b[2], b[3]) for b in self._blocks if b[2]],
            exit_state=None if stopped else exit_state, trace=self.events)


def make_time_table(rows: Sequence[Tuple[str, float, str, int]]) -> Dict[str, Tuple[float, int, int]]:
    """時間の定数の行 (id, 秒, 根拠の種類, 区分の番号) から、Tally に渡す表を作る。根拠が「不明」の行は 0 秒にする。"""
    table = {}   # type: Dict[str, Tuple[float, int, int]]
    for ident, sec, label, gi in rows:
        if ident in table or label not in TIME_LABELS or not 0 <= gi < N_GT or sec < 0:
            raise ContractError("O01", "時間の定数の表")
        li = TIME_LABELS.index(label)
        table[ident] = (0.0 if li == _UNKNOWN else float(sec), li, gi)
    return table


# =============================================================================================
# モデルの形
# =============================================================================================
class SectionModel:
    """区間のゲームのモデル。この形に合わせて、model/ の下に作る。引数なしで作れるようにする。

    version（VERSION_PATTERN）・segments(k)（Segment の欄: id は ID_PATTERN、目印は CUE_PATTERN、歩数は 0 以上の整数、
    根拠の種類は STEP_LABELS、下限と上限は -1 か「0 以上・下限 ≦ 歩数 ≦ 上限」、出会いうる歩数は 0 以上・歩数以下、
    終わりの種類は SEG_END_KINDS、歩き方は MOVE_MODES）・events(k)（id は ID_PATTERN、合図は CUE_PATTERN）・
    time_bands（BAND_NAME_PATTERN）・extra_count_types（"other:" ＋ OTHER_NAME_PATTERN）・time_table()（count_types()
    のすべての型に行がある）の形と、id が区間をまたいで重ならず、型の名前とも重ならないことは、自己検査の C03 が照らす。
    """

    version = "v0"                          # モデルの版（VERSION_PATTERN）。模擬のしかたや値を変えたら、必ず変える
    extra_count_types = ()                  # 語彙に足した型（"other:<名前>"）
    time_bands = ()                         # 時刻帯で結果が変わるなら、その名前

    def __init__(self, time_band: Optional[str] = None, move_order: str = MOVE_ORDER_DEFAULT):
        """引数なしで作れる（今までどおり）。move_order は「戦闘の手」の技の組の並べ方（MOVE_ORDERS の説明）。
        MOVE_ORDERS に無い値は、約束の誤り（ContractError Q07）。モデルの側で __init__ を足すときも、この 2 つの引数を
        受けて、この __init__ に渡す。"""
        if type(move_order) is not str or move_order not in MOVE_ORDERS:
            raise ContractError("Q07", "move_order の値")
        self.time_band = time_band
        self.move_order = move_order

    def count_types(self) -> Tuple[str, ...]:
        return VOCAB_IDS + tuple(self.extra_count_types)

    def n_sections(self) -> int:
        raise NotImplementedError

    def initial_state(self) -> Any:
        """通しの始まりの状態（素の値の木）。"""
        raise NotImplementedError

    def segments(self, k: int) -> Sequence[Segment]:
        raise NotImplementedError

    def events(self, k: int) -> Sequence[Event]:
        raise NotImplementedError

    def time_table(self) -> Dict[str, Tuple[float, int, int]]:
        """時間の定数の表（make_time_table で作り、モデルを作るときに 1 回だけ読む）。"""
        raise NotImplementedError

    def simulate(self, k: int, state: Any, ask: Asker, rng: Streams, tally: Tally) -> Any:
        """区間 k を、入口の状態 state から 1 回模擬して、出口の状態を返す。

        選びがある所では ask に問う。乱数は rng から取る。回数と時間は tally に数えさせる。
        入口の状態を書き換えない。途中で終えるとき（tally.wipe が真・tally.stop_unfinished の後）は None を返す。
        """
        raise NotImplementedError

    def observe(self, state: Any) -> Dict[str, Any]:
        """区間の境目の状態から、画面で読める量（OBS_KEYS のうち、見る所が「いつも」「メニュー」の量）を、すべて取り出す
        （OBS_KEYS の後の説明。自己検査の P05 が照らす）。"""
        raise NotImplementedError

    def catalog(self) -> Tuple[Sequence[CatalogEntry], Sequence[Enable]]:
        """通しで出うる鍵と選択肢の、上からの見積もりと、「ある選択肢が、後の問いの選択肢を増やす」関係。"""
        raise NotImplementedError

    def key_text(self, key: str) -> str:
        """その鍵の所を、人が読む短い文で（手順書に書く言葉）。"""
        raise NotImplementedError

    def option_text(self, key: str, option: str, n: int = 0) -> str:
        """その選択肢を、人が読む短い文で（手順書に書く言葉）。"""
        raise NotImplementedError

    def through_rows(self) -> Optional[Sequence[Row]]:
        """通しを終えられる作戦の表（行の並び。list か tuple）を 1 つ返す。良さは問わない（BUILD_SPEC の段 2）。

        まだ表を作っていなければ None を返す（自己検査は C02 を「当てていない」と出す）。作った表は、行の並びで返す。
        空の並びもあり得る（行の無い表で、通しを終えられる）。空の並びも、行の無い表として C02 を当てる。
        """
        return None


# =============================================================================================
# 模擬の口（統括と自己検査と、構成側の試験が、同じ物を使う）
# =============================================================================================
def run_section(model: SectionModel, k: int, state: Any, policy: Policy, seed: int, run: int,
                tracing: bool = False, check: bool = False, record: Optional[set] = None) -> Outcome:
    """区間 k を 1 回模擬する。乱数の流れは（seed, run, k）で決まる。check が真なら、問いと型の形も確かめる（遅い）。"""
    tally = Tally(model.time_table(), tracing, model.count_types() if check else None)
    ask = Asker(policy, check, tally if tracing else None)
    exit_state = model.simulate(k, state, ask, Streams(seed, run, k, record), tally)
    return tally.finish(exit_state, ask.log)


def run_through(model: SectionModel, policy: Policy, seed: int, run: int, cut: bool = False,
                tracing: bool = False, check: bool = False, record: Optional[set] = None) -> List[Outcome]:
    """区間 0 から順に、出口の状態を次の入口に渡して、通しを 1 本模擬する（途中で終えた区間で止まる）。

    cut が真なら、境目ごとに、状態を保存して読み戻してから渡す。
    """
    state = model.initial_state()
    outs = []   # type: List[Outcome]
    for k in range(model.n_sections()):
        out = run_section(model, k, state, policy, seed, run, tracing, check, record)
        outs.append(out)
        if out.exit_state is None:
            break
        state = load_state(dump_state(out.exit_state)) if cut else out.exit_state
    return outs


def finished(outs: Sequence[Outcome], n_sections: int) -> bool:
    """通しを終えたか（すべての区間を、途中で終えずに模擬できたか）。"""
    return len(outs) == n_sections and outs[-1].exit_state is not None


def game_time_total(outs: Sequence[Outcome]) -> float:
    return sum(sum(o.game_time) for o in outs)


def outcome_digest(out: Outcome, with_rows: bool = True) -> str:
    """結果を比べるための指紋（trace を除く、すべての欄から作る）。with_rows が偽なら、従った行の番号を除く。"""
    body = {
        "cnt": out.cnt, "seg": out.seg_cnt, "ev": out.event_cnt, "gt": [repr(x) for x in out.game_time],
        "gtt": {t: repr(v) for t, v in out.gt_by_type.items()}, "gtl": [[repr(x) for x in r] for r in out.gt_by_label],
        "unk": out.unknown_cnt, "w": [out.n_wipes, out.wipe_streak, out.aborted, out.unfinished],
        "fw": out.first_wipe_cnt, "fwt": None if out.first_wipe_game_time is None else [repr(x) for x in out.first_wipe_game_time],
        "unr": out.unreached, "dec": [list(d if with_rows else d[:3]) for d in out.decisions],
        "blk": [[b[0], b[1], b[2], repr(b[3])] for b in out.blocks],
        "exit": None if out.exit_state is None else state_key(out.exit_state),
    }
    return hashlib.sha256(json.dumps(body, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:32]
