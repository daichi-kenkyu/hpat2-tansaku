# -*- coding: utf-8 -*-
"""作り物の小さなモデル（約束 0.7.0 の使い方の例）。

名前も、値も、仕組みも、すべて作り物である（実際のゲームの物ではない。写さない）。
約束の使い方（ask に問う・rng から流れを取る・tally に数えさせる・状態を素の値の木にする）だけを見る。
この例は、形を示すための作り物で、「道具を使う」の機会は、一部だけを置いている。本物のモデルは、BUILD_SPEC.md §4.4 の
13（道具を使う）の機会を、すべて置く。

作り物の世界: 3 つの区間。区間 0 ＝ はじまりの家 → 店1 → 道1（みならいA・野生）→ 草むら1 → 町2。
区間 1 ＝ 町2（回復・箱1・巻物A）→ 分かれ目1（近道〔みならいB と必ず戦う〕／遠回り）→ かしらの家。区間 2 ＝ かしらとの戦闘。
問う種類: 最初のポケモン・店・トレーナー・野生・探す・鍛える・回復・拾う・道具を使う・道・並び・戦闘の手・次に出す・
技を覚える・進化。ある選びが、後の選択肢を増やす（玉A を買う → 捕まえられる → 並び・入れ替えの選択肢が増える。
箱1 を拾う → 巻物A を使える → 技の選択肢が増える。薬A を買う → 戦闘で使える）。

この例が示す決まり（BUILD_SPEC と約束の説明）:
- 個体の番号は、手に入れる機会ごとに前もって決める（CATCH_NO。手に入れなかった通しでは欠番。1 つの機会で 1 体まで）。
- トレーナーとの戦闘の名前は「<名前>＠<場所>」。野生の戦闘の乱数の流れの名前は「野生＠<場所>」。
- 全滅したら、戻される所から全滅した所まで戻る（戻る途中の野生の出会いも模擬する）。
- 「鍛える」で先頭が倒れたら、その「鍛える」を終える（届かなかった印）。「探す」「鍛える」の出会いの数は、状態に入れる。
- trace の名前・数・戦闘の印は、tally.tracing が真のときだけ作る。
- 「戦闘の手」の技の組の並べ方は、モデルを作るときの move_order による（0.7.0）。"見込み"（既定）では、作り物の世界の
  ダメージの見込み（_expect。乱数を引かずに、運に依る所〔急所・幅〕の平均と、当たる割合から計算する）の大きい順。
  同じなら、技の一覧の上から。"一覧" では、技の一覧の上から（0.6.0 と同じ）。入れ替え・道具・ボール・逃げるの並びは
  変えない。
- 技の並びは、1 つの戦闘の中で、相手・場に出ている個体・その個体の技の組の組み合わせごとに、初めて問う時に 1 度だけ
  決め、状態（"技の並び"）に入れる。後で問う時は、決めた並びから PP の残る技を、その順のまま返す。戦闘が終わったら
  捨てる。見込みの計算では、画面に出ない強さ（"強"）を、通しごとの値でなく、平均の値（MEAN_STRENGTH）に置く。
- カーソルの回数は、選択肢の並びの位置でなく、作り物の画面の位置で数える（技は、画面の技の一覧の中の位置。並べ方で
  変わらない。_Run.cursor）。
- 「戦闘の手」は、選択肢が 1 つだけでも問う。
"""
from api.section_model_api import (
    GT_MOVE_SEG, GT_OTHER, GT_TEXT, LOOP_CAPS, MOVE_ORDER_DEFAULT, NUM_MAX, CatalogEntry, Enable, Event, SectionModel,
    Segment, dump_state, load_state, make_time_table,
)

BEATS = {"赤": "緑", "緑": "青", "青": "赤"}   # 作り物の相性（左が右に強い）
# 種類: (属性, 体力の元, 力の元, 守りの元, 速さの元, 進化先, 進化するレベル, その属性の技)
SPECIES = {
    "アルファ": ("赤", 12, 6, 5, 6, "アルファ改", 8, "赤の技"),
    "ベータ": ("青", 13, 5, 6, 5, "ベータ改", 8, "青の技"),
    "ガンマ": ("緑", 11, 6, 5, 7, "ガンマ改", 8, "緑の技"),
    "アルファ改": ("赤", 16, 9, 7, 8, "", 0, "赤の技"),
    "ベータ改": ("青", 18, 7, 9, 7, "", 0, "青の技"),
    "ガンマ改": ("緑", 15, 9, 7, 10, "", 0, "緑の技"),
    "デルタ": ("緑", 10, 5, 4, 6, "", 0, "緑の技"),
    "イプシロン": ("青", 12, 6, 6, 4, "", 0, "青の技"),
    "オメガ": ("赤", 14, 7, 6, 6, "", 0, "赤の技"),
}
# 技: (属性, 威力, 命中〔100 のうち〕, PP)。「技ホ」は、作り物の世界で、PP の残る技が無いときに出す技。
MOVES = {
    "技イ": ("無", 40, 100, 30), "赤の技": ("赤", 50, 95, 15), "青の技": ("青", 50, 95, 15), "緑の技": ("緑", 50, 95, 15),
    "技ハ": ("無", 70, 85, 10), "技ニ": ("緑", 65, 90, 10), "技ホ": ("無", 20, 100, 9999),
}
MEAN_STRENGTH = 1.5           # 画面に出ない強さ（"強"。0〜3 の 4 通りが同じ割合）の平均の値（見込みの計算にだけ使う）
LEARN_AT = {7: "技ハ"}        # このレベルで覚えようとする技
MAX_MOVES = 2                 # 作り物の決まり: 技は 2 つまで
TURN_CAP = 60                 # 1 回の戦闘のターンの数の上限（計算の守り）
START, PRICE = ("アルファ", "ベータ", "ガンマ"), {"薬A": 100, "玉A": 150}
# トレーナーとの戦闘の名前（「<名前>＠<場所>」）
MINA, MINB, KASHIRA = "みならいA＠道1", "みならいB＠道2", "かしら＠かしらの家"
POS = {"はじまりの家": 0, "道1前": 6, "道1後": 18, "草むら1": 30, "町2": 40, "箱1": 46, "分かれ目1": 50,
       "道2近": 50, "道2遠": 50, "かしらの家": 62}   # 戻る道の歩数を出すための、作り物の位置
SEGMENTS = {
    0: (Segment("道1前", "はじまりの家の扉", "立て札", 12, "既定", encounter_steps=6),
        Segment("道1後", "立て札", "草むら1 の入口", 12, "既定", encounter_steps=6)),
    1: (Segment("道2近", "分かれ目1", "かしらの家の扉", 10, "既定", end_kind="画面の切り替え"),
        Segment("道2遠", "分かれ目1", "かしらの家の扉", 40, "既定", encounter_steps=20, end_kind="画面の切り替え")),
    2: (),
}
SEG = {s.id: s for segs in SEGMENTS.values() for s in segs}
# 戻る道で野生に出会いうる所（場所, 始まりの位置, 終わりの位置）。経路の区間の、出会いうるマスの所。
ZONES = tuple((s.id, POS[s.id], POS[s.id] + s.encounter_steps) for segs in SEGMENTS.values() for s in segs
              if s.encounter_steps)
# 個体の番号: 最初のポケモンは 1。ポケモンを手に入れうる所と種類の組（道の表の順）に、2 から前もって振る。
CATCH_NO = {("道1前", "デルタ"): 2, ("道1後", "デルタ"): 3, ("草むら1", "デルタ"): 4, ("道2遠", "デルタ"): 5}
WHO_TEXT = dict([(1, "最初のポケモン")] + [(n, "%s で捕まえた %s" % pk) for pk, n in CATCH_NO.items()])
EVENTS = {0: (Event("ev_はじまり", "家の中で話が始まる"),), 1: (),
          2: (Event("ev_かしらの前", "かしらが立っている"), Event("ev_かしらに勝った", "かしらが道をあける"))}
_TIME_ROWS = (
    ("walk_step", 0.25, "既定", GT_MOVE_SEG), ("run_step", 0.13, "既定", GT_MOVE_SEG), ("other_step", 0.2, "既定", GT_MOVE_SEG),
    ("face", 0.0, "不明", GT_OTHER), ("transition", 1.0, "既定", GT_OTHER), ("text", 0.8, "既定", GT_TEXT),
    ("choice", 0.0, "既定", GT_OTHER), ("name_char", 0.0, "既定", GT_OTHER), ("menu_open", 0.3, "既定", GT_OTHER),
    ("cursor", 0.0, "既定", GT_OTHER), ("confirm", 0.0, "既定", GT_OTHER), ("back", 0.0, "既定", GT_OTHER),
    ("battle_wild", 6.0, "既定", GT_OTHER), ("battle_trainer", 8.0, "既定", GT_OTHER), ("turn", 0.0, "既定", GT_OTHER),
    ("battle_text", 1.0, "既定", GT_TEXT), ("battle_text_auto", 1.2, "既定", GT_TEXT), ("battle_anim", 1.5, "既定", GT_OTHER),
    ("ball", 3.0, "既定", GT_OTHER), ("level_up", 2.0, "既定", GT_OTHER), ("learn", 2.0, "既定", GT_OTHER),
    ("evolve", 12.0, "既定", GT_OTHER), ("battle_end", 2.5, "既定", GT_OTHER), ("event", 5.0, "既定", GT_OTHER),
    ("heal", 6.0, "既定", GT_OTHER), ("ev_はじまり", 20.0, "既定", GT_OTHER), ("ev_かしらの前", 4.0, "既定", GT_OTHER),
    ("ev_かしらに勝った", 10.0, "既定", GT_OTHER), ("transition:全滅", 25.0, "既定", GT_OTHER),
    ("event:待ち", 0.0, "不明", GT_OTHER),
)

# 通しを終えられる作戦の表の例（良さは問わない。既定だけの表〔空の表〕では、この作り物は通しを終えない）
THROUGH_ROWS = (
    ("戦闘の手/野生/*", "自分のHPが赤", None, "道具:薬A", 0),   # 「鍛える」の間に先頭が倒れないように
    ("トレーナー/" + MINA, "いつも", None, "戦う", 0),
    ("店/店1/薬A", "いつも", None, "数", 3),
    ("鍛える/草むら1", "いつも", None, "レベル", 11),
    ("回復/町2", "いつも", None, "寄る", 0),
    ("戦闘の手/%s/*" % KASHIRA, "自分のHPが赤", None, "道具:薬A", 0),
)
# もう 1 つの例（捕まえて、並びを替え、巻物を使う。選びが後の選択肢を増やす形を通る）
VARIANT_ROWS = (
    ("最初のポケモン", "いつも", None, "ベータ", 0),
    ("店/店1/薬A", "いつも", None, "数", 1),
    ("店/店1/玉A", "いつも", None, "買えるだけ", 0),
    ("探す/草むら1", "いつも", None, "デルタ", 12),
    ("鍛える/草むら1", "いつも", None, "レベル", 12),
    ("回復/町2", "いつも", None, "寄る", 0),
    ("拾う/箱1", "いつも", None, "拾う", 0),
    ("道具を使う/箱1の後/巻物A", "いつも", None, "個体1", 0),
    ("技を覚える/個体1/技ニ", "いつも", None, "忘れる:技イ", 0),
    ("道/分かれ目1", "いつも", None, "遠回り", 0),
    ("野生/道2遠/デルタ", "いつも", None, "戦う", 0),
    ("並び/" + KASHIRA, "この相手に全滅したことがある", None, "個体4", 0),
    ("戦闘の手/%s/オメガ/個体4" % KASHIRA, "いつも", None, "入れ替え:個体1", 0),
    ("戦闘の手/%s/*" % KASHIRA, "自分のHPが赤", None, "道具:薬A", 0),
    ("戦闘の手/%s/オメガ/*" % KASHIRA, "いつも", None, "技:青の技", 0),
)


def _max_hp(mon):
    return SPECIES[mon["種"]][1] + 2 * mon["Lv"]


def _color(hp, top):
    return "緑" if hp * 2 > top else ("黄" if hp * 5 > top else "赤")


def _foe(name, lv):
    sp = SPECIES[name]
    return {"種": name, "Lv": lv, "HP": sp[1] + 2 * lv, "技": ("技イ", sp[7])}


def _hit(ev, seat, i, atk, df, move, dtype):
    """減る量（外れたら 0）。席は seat、自分は i=0・相手は i=1。"""
    mtype, power, acc, _ = MOVES[move]
    if not ev.chance(acc, 100, seat, "命中", i):
        return 0
    dmg = power * atk // (8 * df) + 1
    if BEATS.get(mtype) == dtype:
        dmg *= 2
    elif BEATS.get(dtype) == mtype:
        dmg = (dmg + 1) // 2
    if ev.chance(1, 16, seat, "急所", i):
        dmg = dmg * 3 // 2
    return max(1, dmg * (85 + ev.below(16, seat, "幅", i)) // 100)


def _expect(atk, df, move, dtype):
    """作り物の世界のダメージの見込み（_hit の平均。乱数を引かない）。比べるだけなので、
    （当たる割合〔100 のうち〕）×（急所の重み 15 と 1）×（幅の 16 通り）の和にする（本当の平均の 100×16×16 倍）。
    相手の残りの HP では頭打ちにしない。atk には、画面に出ない強さを平均の値（MEAN_STRENGTH）に置いた値を渡す
    （半端の 0.5 を含みうる。2 進の小数でちょうど表せる値なので、どのプロセスでも同じ値になる）。"""
    mtype, power, acc, _ = MOVES[move]
    base = power * atk // (8 * df) + 1
    if BEATS.get(mtype) == dtype:
        base *= 2
    elif BEATS.get(dtype) == mtype:
        base = (base + 1) // 2
    total = 0
    for weight, dmg in ((15, base), (1, base * 3 // 2)):
        total += weight * sum(max(1, dmg * (85 + r) // 100) for r in range(16))
    return acc * total


def _who(field):
    """「個体<番号>」を、手順書の言葉に（番号から、そのまま決まる）。"""
    return WHO_TEXT.get(int(field[2:]), field) if field.startswith("個体") else field


class _Run:
    """1 回の区間の模擬（作り物の世界の決まりを、ここに書く）。"""

    def __init__(self, st, ask, rng, tally, move_order=MOVE_ORDER_DEFAULT):
        self.st, self.ask, self.rng, self.t = st, ask, rng, tally
        self.move_order = move_order   # 「戦闘の手」の技の組の並べ方（"見込み" か "一覧"）
        self.bid = ""
        self.bq = False   # いま問うている問いの鍵に、欄「戦闘」があるか（「この相手との全滅の回数」を読めるか）
        self.c = None     # 戦闘の中の、いまの様子（自分・相手・相手への行動の回数・相手が使った技）

    def q(self, key, opts, bid=None):
        """問う。bid は、鍵の欄「戦闘」があるときの、その戦闘の名前。"""
        if bid is not None:
            self.bid = bid
        self.bq = bid is not None
        return self.ask(key, opts, self.obs)

    # ---- 画面の量 ----
    def obs(self, name):
        st, c = self.st, self.c
        base, _, q = name.partition(":")
        if base == "場所":
            return st["所"]
        if base == "所持金":
            return st["金"]
        if base == "道具の数":
            return st["道具"].get(q, 0)
        if base == "手持ちの数":
            return len(st["手"])
        if base == "手持ちの種類":
            return tuple(m["種"] for m in st["手"])
        if base == "先頭のレベル":
            return st["手"][0]["Lv"] if st["手"] else None
        if base == "この相手との全滅の回数":
            return self.t.wipes_at(self.bid) if self.bq else None   # 欄「戦闘」の無い鍵では None
        if base.startswith("個体"):
            who, _, move = q.partition(":")
            mon = self.mon(who)
            if base == "個体の種類":
                return mon["種"]
            if base == "個体のレベル":
                return mon["Lv"]
            if base == "個体のHP":
                return mon["HP"]
            if base == "個体の最大HP":
                return _max_hp(mon)
            if base == "個体の状態異常":
                return ""
            if base == "個体の技":
                return tuple(mv[0] for mv in mon["技"])
            return dict((mv[0], mv[1]) for mv in mon["技"]).get(move, 0)
        if c is None:
            return None   # 戦闘の外では、戦闘の量は読めない
        if base == "自分の個体":
            return "個体%d" % c["me"]["番"]
        if base == "自分のHPの色":
            return _color(c["me"]["HP"], _max_hp(c["me"]))
        if base == "相手の名前":
            return c["foe"]["種"]
        if base == "相手のレベル":
            return c["foe"]["Lv"]
        if base == "相手のHPの色":
            return _color(c["foe"]["HP"], SPECIES[c["foe"]["種"]][1] + 2 * c["foe"]["Lv"])
        if base == "相手が使った技":
            return c["used"]
        if base == "相手への行動の回数":
            return c["acts"]
        return ""   # 自分の状態異常・相手の状態異常（作り物には無い）

    def mon(self, who):
        n = int(who[2:])
        for m in self.st["手"]:
            if m["番"] == n:
                return m
        raise KeyError(who)

    def got(self, no):
        """その機会の個体を、もう手に入れたか。"""
        return any(m["番"] == no for m in self.st["手"])

    def add_mon(self, name, lv, ev, no):
        mon = {"番": no, "種": name, "Lv": lv, "exp": 0, "強": ev.below(4, 0, "強さ"),
               "技": [["技イ", MOVES["技イ"][3]], [SPECIES[name][7], 15]]}
        mon["HP"] = _max_hp(mon)
        self.st["手"].append(mon)

    def heal_all(self):
        for m in self.st["手"]:
            m["HP"] = _max_hp(m)
            for mv in m["技"]:
                mv[1] = MOVES[mv[0]][3]

    # ---- 数える（trace の名前・数・戦闘の印は、tally.tracing が真のときだけ作る） ----
    def bt(self, typ, n=1, who="", kind="そのほか", names=None, hp=False):
        """戦闘の中の型を数える。hp が真なら、その時の自分の HP と最大を、trace に書く。"""
        t = self.t
        if not t.tracing:
            t.count(typ, n)
            return
        nums = None
        if hp and self.c is not None:
            me = self.c["me"]
            nums = {"自分のHP": me["HP"], "自分の最大HP": _max_hp(me)}
        t.count(typ, n, names=names, numbers=nums, battle={"主体": who, "種類": kind})

    # ---- 全滅の後 ----
    def wiped(self, bid, here, rematch):
        """全滅した。途中で終えるなら False。戻される所（最後に寄った回復の施設。無ければ、はじまりの家）から here まで戻る。
        戻る途中の野生の戦闘でも全滅したら、また戻される所から戻る。"""
        st, t = self.st, self.t
        wild_lost = not rematch
        while True:
            if t.wipe(bid):
                return False
            self.bt("battle_text", 2)
            t.count("transition", 1, "transition:全滅")   # 定数を「<id>:<修飾>」で分ける例
            t.count("text", 4)
            self.heal_all()
            t.block("そのほか", "戻る道")
            r = self.go_back(here)
            if r is None:
                return False
            if r:
                break
            bid, wild_lost = "野生", True   # 戻る途中の野生の戦闘で全滅した
        t.wipe_return()
        if wild_lost:
            t.won("野生")   # 野生の戦闘は、もう一度戦わないので、戻った時に数えを終える
        return True

    def go_back(self, here):
        """戻される所から here まで走って戻る（経路の区間の外の歩数）。途中の出会いも模擬する。
        着いたら True、途中の野生の戦闘で全滅したら False、計算を終えなかったら None。"""
        st, t = self.st, self.t
        ev = self.rng.event("道", "戻る道")
        run = 0
        for i, p in enumerate(range(POS[st["戻"]], POS[here])):
            run += 1
            zone = next((z for z, a, b in ZONES if a <= p < b), None)
            if zone and ev.chance(1, 8, i, "出会い"):
                t.count("run_step", run, off=True)
                run = 0
                r = self.wild(zone, "通る")
                if r is None:
                    return None
                t.block("そのほか", "戻る道")
                if r == "全滅":
                    return False
        t.count("run_step", run, off=True)
        return True

    # ---- 育つ ----
    def gain(self, mon, exp):
        t = self.t
        mon["exp"] += exp
        self.bt("battle_text", who="自分", kind="経験を得た")
        while mon["exp"] >= 15 * mon["Lv"]:
            mon["exp"] -= 15 * mon["Lv"]
            mon["Lv"] += 1
            mon["HP"] += 2
            t.count("level_up")
            self.bt("battle_text", who="自分", kind="レベルが上がった")
            new = LEARN_AT.get(mon["Lv"])
            if new:
                self.learn(mon, new)

    def learn(self, mon, move):
        t = self.t
        names = [mv[0] for mv in mon["技"]]
        if move in names:
            return
        t.count("learn")
        if len(names) < MAX_MOVES:
            mon["技"].append([move, MOVES[move][3]])
            t.count("text")
            return
        opts = ("覚えない",) + tuple("忘れる:" + n for n in names)
        opt, _ = self.q("技を覚える/個体%d/%s" % (mon["番"], move), opts)
        t.count("choice", 2)
        t.count("text", 3)
        if opt != "覚えない":
            mon["技"][names.index(opt[4:])] = [move, MOVES[move][3]]

    def after_battle(self):
        """戦闘の後: 進化の問い。"""
        t = self.t
        for mon in self.st["手"]:
            sp = SPECIES[mon["種"]]
            if sp[5] and mon["Lv"] >= sp[6] and mon["HP"] > 0:
                opt, _ = self.q("進化/個体%d" % mon["番"], ("させる", "止める"))
                if opt == "させる":
                    lost = _max_hp(mon) - mon["HP"]
                    mon["種"] = sp[5]
                    mon["技"] = [[sp[7] if mv[0] == sp[7] else mv[0], mv[1]] for mv in mon["技"]]
                    mon["HP"] = _max_hp(mon) - lost
                    t.count("evolve")
                    t.count("text", 3)
                else:
                    t.count("back")
                    t.count("text")

    # ---- 戦闘 ----
    def fight(self, bid, foes, wild, intent="戦う", wild_key="", stream=None, ball_ok=False):
        """戦闘 1 回。"勝ち"・"逃げた"・"捕まえた"・"全滅" を返す。計算を終えなかったら None。
        stream は、乱数の流れの名前（野生の戦闘は「野生＠<場所>」。省けば bid）。ball_ok は、この戦闘の相手を
        捕まえられるか（その機会の個体を、まだ手に入れていない野生の戦闘）。"""
        try:
            return self._fight(bid, foes, wild, intent, wild_key, stream or bid, ball_ok)
        finally:
            self.c = None   # 戦闘が終わったら、戦闘の量は読めない
            self.st["技の並び"] = {}   # 戦闘が終わったら、この戦闘で決めた技の並びを捨てる

    def hand_moves(self, me, foe):
        """「戦闘の手」の技の組: PP の残る技を、この戦闘で決めた並びの順に（無ければ「技:技ホ」だけ）。
        並びは、相手・個体・技の組の組み合わせごとに、この戦闘で初めて問う時に 1 度だけ決めて、状態に入れる。"""
        names = [mv[0] for mv in me["技"]]
        memo = self.st.setdefault("技の並び", {})
        k = "%s/個体%d/%s" % (foe["種"], me["番"], "・".join(sorted(names)))
        order = memo.get(k)
        if order is None:
            order = list(names)
            if self.move_order == "見込み":
                # ダメージの見込みの大きい順（同じなら、技の一覧の上から ＝ 並べ替えは安定）。乱数を引かない。
                # 画面に出ない強さは、平均の値に置く（通しごとの値を使わない）
                fsp = SPECIES[foe["種"]]
                atk = SPECIES[me["種"]][2] + me["Lv"] + MEAN_STRENGTH
                df = fsp[3] + foe["Lv"]
                order = sorted(names, key=lambda m: -_expect(atk, df, m, fsp[0]))
            memo[k] = order
        pp = dict((mv[0], mv[1]) for mv in me["技"])
        return tuple("技:" + m for m in order if pp.get(m, 0) > 0) or ("技:技ホ",)

    @staticmethod
    def cursor(me, opts, act):
        """作り物の画面で、行動を選ぶまでのカーソルの回数（並べ方に依らない）。技は、画面の技の一覧の中の位置
        （「技ホ」は 0）。ほかの手は、1 ＋ 技でない選択肢の中の位置。"""
        if act.startswith("技:"):
            names = [mv[0] for mv in me["技"]]
            return names.index(act[2:]) if act[2:] in names else 0
        return 1 + [o for o in opts if not o.startswith("技:")].index(act)

    def _fight(self, bid, foes, wild, intent, wild_key, stream, ball_ok):
        st, t = self.st, self.t
        t.block("戦闘", bid)
        ev = self.rng.event("戦闘", stream)
        self.bid = bid
        me = next(m for m in st["手"] if m["HP"] > 0)
        fi = 0
        c = self.c = {"me": me, "foe": foes[0], "acts": 0, "used": ()}
        if wild:
            self.bt("battle_wild", hp=True)
        else:
            self.bt("battle_trainer", names={"人物": bid} if t.tracing else None, hp=True)
        self.bt("battle_text", 2, who="相手", kind="出てきた")
        flee_fail = 0
        for seat in range(TURN_CAP):
            foe = c["foe"]
            my_move = None
            # --- 自分の行動を決める ---
            if intent == "逃げる" and flee_fail < LOOP_CAPS["逃げる"]:
                act = "逃げる"
                t.count("cursor", 2)
            else:
                moves = self.hand_moves(me, foe)
                others = tuple("入れ替え:個体%d" % m["番"] for m in st["手"] if m is not me and m["HP"] > 0)
                drug = ("道具:薬A",) if st["道具"].get("薬A", 0) > 0 else ()
                ball = ("ボール:玉A",) if ball_ok and st["道具"].get("玉A", 0) > 0 else ()
                opts = (ball + moves if intent == "捕まえる" else moves) + others + drug
                opts += (() if intent == "捕まえる" else ball) + (("逃げる",) if wild else ())
                key = "戦闘の手/%s/%s/個体%d" % (bid, foe["種"], me["番"])
                act, _ = self.q(key, opts, bid)   # 選択肢が 1 つだけでも問う
                t.count("cursor", self.cursor(me, opts, act))
            self.bt("turn", who="自分")
            t.count("confirm", 2)
            c["acts"] += 1
            # --- 自分の行動 ---
            if act == "逃げる":
                if ev.chance(3, 4, seat, "逃げる"):
                    self.bt("battle_text", who="自分", kind="逃げた")
                    self.bt("battle_end", hp=True)
                    return "逃げた"
                flee_fail += 1
                self.bt("battle_text", who="自分", kind="逃げられなかった")
                if flee_fail == LOOP_CAPS["逃げる"] and wild_key:
                    t.unreached(wild_key)
            elif act.startswith("ボール:"):
                st["道具"]["玉A"] -= 1
                self.bt("ball", who="自分", kind="道具を使った", names={"道具": "玉A"} if t.tracing else None)
                top = SPECIES[foe["種"]][1] + 2 * foe["Lv"]
                if ev.chance({"緑": 1, "黄": 2, "赤": 3}[_color(foe["HP"], top)], 4, seat, "捕まえる"):
                    self.bt("battle_text", 2, who="自分", kind="捕まえた")
                    self.bt("battle_end", hp=True)
                    no = CATCH_NO[(wild_key.split("/")[1], foe["種"])]
                    self.add_mon(foe["種"], foe["Lv"], self.rng.event("捕まえる", "個体%d" % no), no)
                    return "捕まえた"
                self.bt("battle_text", who="自分", kind="捕まえられなかった")
            elif act.startswith("入れ替え:"):
                self.bt("battle_anim", who="自分", kind="戻った")
                self.bt("battle_text", who="自分", kind="戻った")
                me = c["me"] = self.mon(act[5:])
                self.bt("battle_anim", who="自分", kind="出てきた")
                self.bt("battle_text", who="自分", kind="出てきた")
            elif act.startswith("道具:"):
                st["道具"]["薬A"] -= 1
                me["HP"] = min(_max_hp(me), me["HP"] + 20)   # 戦闘の中の道具は、場に出ている個体に使う
                self.bt("battle_text", who="自分", kind="道具を使った", names={"道具": "薬A"} if t.tracing else None)
                self.bt("battle_anim", who="自分", kind="体力が変わった", hp=True)
            else:
                my_move = act[2:]
            # --- 順に動く（自分が先かは、速さで。同じなら運で） ---
            fsp = SPECIES[foe["種"]]
            msp = SPECIES[me["種"]]
            foe_move = foe["技"][ev.below(len(foe["技"]), seat, "相手の技")]
            first = my_move is not None and (msp[4] + me["Lv"] > fsp[4] + foe["Lv"] or (
                msp[4] + me["Lv"] == fsp[4] + foe["Lv"] and ev.chance(1, 2, seat, "順")))
            for who in (("自分", "相手") if first else ("相手", "自分")):
                if who == "自分":
                    if my_move is None or me["HP"] <= 0:
                        continue
                    for mv in me["技"]:
                        if mv[0] == my_move:
                            mv[1] -= 1
                    d = _hit(ev, seat, 0, msp[2] + me["Lv"] + me["強"], fsp[3] + foe["Lv"], my_move, fsp[0])
                    self.bt("battle_text", who="自分", kind="技を使った", names={"技": my_move} if t.tracing else None)
                    if d:
                        self.bt("battle_anim", who="相手", kind="体力が変わった")
                    else:
                        self.bt("battle_text", who="自分", kind="外れた")
                    foe["HP"] -= d
                    if foe["HP"] <= 0:
                        self.bt("battle_anim", who="相手", kind="倒れた")
                        self.bt("battle_text", who="相手", kind="倒れた")
                        self.gain(me, foe["Lv"] * (12 if wild else 18))
                        fi += 1
                        if fi == len(foes):
                            self.bt("battle_end", hp=True)
                            if not wild:
                                self.bt("battle_text", 2, kind="賞金")
                                st["金"] += 20 * foe["Lv"]
                            return "勝ち"
                        c["foe"], c["acts"], c["used"] = foes[fi], 0, ()
                        self.bt("battle_anim", who="相手", kind="出てきた")
                        self.bt("battle_text", who="相手", kind="出てきた")
                        break   # 相手が替わったら、このターンは終わり
                else:
                    if foe["HP"] <= 0:
                        continue
                    d = _hit(ev, seat, 1, fsp[2] + foe["Lv"], msp[3] + me["Lv"], foe_move, msp[0])
                    if foe_move not in c["used"]:
                        c["used"] += (foe_move,)
                    me["HP"] = max(0, me["HP"] - d)
                    self.bt("battle_text_auto", who="相手", kind="技を使った",
                            names={"技": foe_move} if t.tracing else None)
                    if d:
                        self.bt("battle_anim", who="自分", kind="体力が変わった", hp=True)
                    else:
                        self.bt("battle_text_auto", who="相手", kind="外れた")
                    if me["HP"] <= 0:
                        self.bt("battle_anim", who="自分", kind="倒れた")
                        self.bt("battle_text", who="自分", kind="倒れた")
                        rest = tuple("個体%d" % m["番"] for m in st["手"] if m["HP"] > 0)
                        if not rest:
                            return "全滅"
                        nxt = rest[0]
                        if len(rest) > 1:
                            nxt, _ = self.q("次に出す/%s/%s" % (bid, foe["種"]), rest, bid)
                            t.count("cursor", rest.index(nxt))
                        t.count("confirm")
                        me = c["me"] = self.mon(nxt)
                        self.bt("battle_anim", who="自分", kind="出てきた")
                        break
        t.stop_unfinished()
        return None

    def trainer(self, bid, spec, here, before=None):
        """トレーナーとの戦闘（全滅したら、戻ってから、もう一度戦う）。途中で終えるなら False。"""
        while True:
            if before is not None:
                before()
            r = self.fight(bid, [_foe(n, lv) for n, lv in spec], False)
            if r is None:
                return False
            if r == "勝ち":
                self.t.won(bid)
                self.st["済"].append(bid)
                self.after_battle()
                return True
            if not self.wiped(bid, here, True):
                return False

    def wild(self, place, mode, target=""):
        """野生との出会い 1 回（place は、鍵の欄「場所」の名前）。fight の返り（"全滅" は、呼んだ側が扱う）。"""
        key = "野生/%s/デルタ" % place
        no = CATCH_NO.get((place, "デルタ"))
        can_catch = self.st["道具"].get("玉A", 0) > 0 and no is not None and not self.got(no)
        if mode == "通る":
            opts = ("逃げる", "戦う") + (("捕まえる",) if can_catch else ())
            act, _ = self.q(key, opts)
        elif mode == "探す":
            act = "捕まえる" if "デルタ" == target and can_catch else "逃げる"
        else:
            act = "戦う"
        r = self.fight("野生", [_foe("デルタ", 3)], True, act, key, "野生＠" + place, can_catch)
        if r in ("勝ち", "捕まえた"):
            self.after_battle()
        return r

    # ---- 移動 ----
    def walk(self, seg_id):
        """経路の区間を通る（途中で全滅したら、戻ってから、始めから通り直す）。途中で終えるなら False。"""
        s, t = SEG[seg_id], self.t
        self.st["所"] = seg_id
        while True:
            t.block("道", seg_id)
            ev = self.rng.event("道", seg_id)
            ok = True
            run = 0
            for step in range(s.steps):
                run += 1
                if step < s.encounter_steps and ev.chance(1, 8, step, "出会い"):
                    t.steps("walk_step", run)
                    run = 0
                    r = self.wild(seg_id, "通る")
                    if r is None:
                        return False
                    t.block("道", seg_id)
                    if r == "全滅":
                        t.segment_partial(seg_id, step + 1)
                        if not self.wiped("野生", seg_id, False):
                            return False
                        ok = False
                        break
            if ok:
                t.steps("walk_step", run)
                t.segment_done(seg_id)
                return True

    def roam(self, place, mode, target, n, key):
        """草むらを歩き回る（探す・鍛える）。途中で終えるなら False。
        出会いの数は、状態に入れる（全滅の後に同じ「探す」「鍛える」に戻ったときは、済んだ数を引いて続けるため）。
        「鍛える」では、先頭が倒れたら（全滅したときは、戻った後に）、目標に届いていなくても終える。"""
        st, t = self.st, self.t
        ev = self.rng.event("道", "歩き回る:" + place)
        step = 0
        cap = n if mode == "探す" else LOOP_CAPS["鍛える"]
        no = CATCH_NO.get((place, target))
        while True:
            met = st["歩"].get(key, 0)
            if mode == "鍛える":
                if st["手"][0]["Lv"] >= n:
                    return True
                if st["手"][0]["HP"] <= 0:
                    t.unreached(key)
                    return True
            if mode == "探す" and (no is None or self.got(no) or st["道具"].get("玉A", 0) <= 0):
                if no is None or not self.got(no):
                    t.unreached(key)
                return True
            if met >= cap:
                t.unreached(key)
                return True
            t.block("決め", key)
            run = 1
            while not ev.chance(1, 5, step, "出会い"):
                step += 1
                run += 1
            step += 1
            t.count("walk_step", run, off=True)
            st["歩"][key] = met + 1
            r = self.wild(place, mode, target)
            if r is None:
                return False
            if r == "全滅" and not self.wiped("野生", place, False):
                return False
            if mode == "鍛える" and (r == "全滅" or st["手"][0]["HP"] <= 0):
                t.unreached(key)
                return True

    def shop(self, shop, goods):
        st, t = self.st, self.t
        inside = False
        for row, item in enumerate(goods):
            have, can = st["道具"].get(item, 0), st["金"] // PRICE[item]
            if can <= 0:
                continue   # いまの所持金で 1 つも買えない品は、問わない
            opt, n = self.q("店/%s/%s" % (shop, item), ("買わない", ("数", min(NUM_MAX, have + can)), "買えるだけ"))
            want = 0 if opt == "買わない" else (can if opt == "買えるだけ" else n - have)
            if want <= 0:
                continue
            t.block("決め", "店/" + shop)
            if not inside:
                inside = True
                t.count("walk_step", 8, off=True)
                t.count("transition", 2)
                t.count("text", 2)
            t.count("cursor", row + want - 1)
            t.count("confirm", 3)
            t.count("text", 2)
            st["金"] -= want * PRICE[item]
            st["道具"][item] = have + want
        if inside:
            t.count("back", 2)

    # ---- 区間 ----
    def section0(self):
        st, t, ask = self.st, self.t, self.ask
        t.block("そのほか", "ev_はじまり")
        t.event("ev_はじまり")
        t.count("text", 30)
        name, _ = ask("最初のポケモン", START)   # 最初のポケモンの問いには、量を添えない（読める量が無い）
        t.count("cursor", START.index(name))
        t.count("confirm", 2)
        t.count("text", 6)
        self.add_mon(name, 5, self.rng.event("通し", "個体1"), 1)
        self.shop("店1", ("薬A", "玉A"))
        if not self.walk("道1前"):
            return False
        if MINA not in st["済"]:
            self.order(MINA)   # 避けられるトレーナーの前では、「並び」（欄は、その戦闘の名前）を先に問う
            act, _ = self.q("トレーナー/" + MINA, ("戦う", "避ける"), MINA)
            seen = act == "戦う" or not self.rng.event("そのほか", "避ける:" + MINA).chance(4, 5, 0, "見つからない")
            if seen:
                t.count("text", 2)
                if not self.trainer(MINA, (("デルタ", 4),), "道1後"):
                    return False
        if not self.walk("道1後"):
            return False
        st["所"] = "草むら1"
        if st["道具"].get("玉A", 0) > 0 and not self.got(CATCH_NO[("草むら1", "デルタ")]):
            key = "探す/草むら1"
            opt, n = self.q(key, ("探さない", ("デルタ", LOOP_CAPS["探す"])))
            if opt != "探さない" and not self.roam("草むら1", "探す", opt, n, key):
                return False
        self.order("草むら1", False)   # 「鍛える」の前に、並びを問う（先頭にした個体が、鍛える相手になる）
        key = "鍛える/草むら1"
        opt, n = self.q(key, ("上げない", ("レベル", 15)))
        if opt == "レベル" and not self.roam("草むら1", "鍛える", "", n, key):
            return False
        t.block("そのほか", "町2に入る")
        t.count("walk_step", 10, off=True)
        t.count("transition")
        st["所"] = "町2"
        return True

    def section1(self):
        st, t = self.st, self.t
        opt, _ = self.q("回復/町2", ("寄らない", "寄る"))
        if opt == "寄る":
            t.block("決め", "回復/町2")
            t.count("walk_step", 6, off=True)
            t.count("transition", 2)
            t.count("text", 3)
            t.count("heal")
            self.heal_all()
            st["戻"] = "町2"
        st["所"] = "箱1"
        if "箱1" not in st["済"]:
            opt, _ = self.q("拾う/箱1", ("拾わない", "拾う"))
            if opt == "拾う":
                t.block("決め", "拾う/箱1")
                t.count("walk_step", 10, off=True)
                t.count("confirm")
                t.count("text", 2)
                st["道具"]["巻物A"] = st["道具"].get("巻物A", 0) + 1
                st["済"].append("箱1")
                self.use_scroll()   # 機会「<手に入れた所の名前>の後」
        st["所"] = "分かれ目1"
        opt, _ = self.q("道/分かれ目1", ("近道", "遠回り"))
        if opt == "近道":
            if not self.walk("道2近"):
                return False
            if MINB not in st["済"]:
                t.count("text", 2)
                if not self.trainer(MINB, (("デルタ", 6), ("デルタ", 6)), "道2近"):
                    return False
        elif not self.walk("道2遠"):
            return False
        t.block("そのほか", "かしらの家に入る")
        t.count("transition")
        st["所"] = "かしらの家"
        return True

    def use_scroll(self):
        st, t = self.st, self.t
        who = tuple("個体%d" % m["番"] for m in st["手"] if "技ニ" not in [mv[0] for mv in m["技"]])
        if not who:
            return
        key = "道具を使う/箱1の後/巻物A"
        opt, _ = self.q(key, ("使わない",) + who)
        if opt != "使わない":
            t.block("決め", key)
            t.count("menu_open")
            t.count("cursor", 3 + who.index(opt))
            t.count("confirm", 3)
            st["道具"]["巻物A"] -= 1
            self.learn(self.mon(opt), "技ニ")
            t.count("back", 2)

    def order(self, name=KASHIRA, battle=True):
        """手持ちの並びを替えるかを問う。name は、戦闘の名前（その戦闘の前）か、場所の名前（その場所の「鍛える」の前）。
        替えるときは、先頭と、選んだ個体を入れ替える。"""
        st, t = self.st, self.t
        if len(st["手"]) < 2:
            return
        key = "並び/" + name
        who = tuple("個体%d" % m["番"] for m in st["手"][1:])
        opt, _ = self.q(key, ("そのまま",) + who, name if battle else None)
        if opt != "そのまま":
            t.block("決め", key)
            t.count("menu_open")
            t.count("cursor", 1 + who.index(opt))
            t.count("confirm", 3)
            t.count("back", 2)
            j = 1 + who.index(opt)
            st["手"][0], st["手"][j] = st["手"][j], st["手"][0]

    def section2(self):
        t = self.t
        t.block("そのほか", "ev_かしらの前")
        t.event("ev_かしらの前")
        t.count("text", 4)
        if not self.trainer(KASHIRA, (("イプシロン", 9), ("オメガ", 11)), "かしらの家", self.order):
            return False
        t.block("そのほか", "ev_かしらに勝った")
        t.event("ev_かしらに勝った")
        t.time("event", "event:待ち")   # 1 つの出来事に、定数を 2 つ当てる例（2 つ目は根拠が「不明」）
        t.count("text", 5)
        return True


class ToyModel(SectionModel):
    version = "toy-71"

    def __init__(self, time_band=None, move_order=MOVE_ORDER_DEFAULT):
        super().__init__(time_band, move_order)   # move_order の値は、約束の側で確かめる
        self._table = make_time_table(_TIME_ROWS)

    def n_sections(self):
        return 3

    def initial_state(self):
        # "技の並び": この戦闘で決めた技の並び（相手・個体・技の組 → 技の名前の並び。戦闘の外では空）
        return {"所": "はじまりの家", "戻": "はじまりの家", "金": 300, "道具": {}, "手": [], "済": [], "歩": {},
                "技の並び": {}}

    def segments(self, k):
        return SEGMENTS[k]

    def events(self, k):
        return EVENTS[k]

    def time_table(self):
        return self._table

    def through_rows(self):
        return THROUGH_ROWS

    def simulate(self, k, state, ask, rng, tally):
        st = load_state(dump_state(state))   # 入口の状態を書き換えないように、写してから使う（写すのは境目だけ）
        run = _Run(st, ask, rng, tally, self.move_order)
        ok =(run.section0, run.section1, run.section2)[k]()
        return st if ok else None

    def observe(self, state):
        run = _Run(state, None, None, None)
        out = {}
        for name in ("場所", "所持金", "手持ちの数", "手持ちの種類", "先頭のレベル"):
            out[name] = run.obs(name)
        for item in sorted(state["道具"]):
            out["道具の数:" + item] = state["道具"][item]
        for m in state["手"]:
            who = "個体%d" % m["番"]
            for name in ("個体の種類", "個体のレベル", "個体のHP", "個体の最大HP", "個体の状態異常", "個体の技"):
                out[name + ":" + who] = run.obs(name + ":" + who)
            for mv in m["技"]:
                out["個体のPP:%s:%s" % (who, mv[0])] = mv[1]
        return out

    def catalog(self):
        e = CatalogEntry
        wild = ("逃げる", "戦う", "捕まえる")
        hand = ("技:*", "入れ替え:個体*", "道具:薬A")
        entries = (
            e("最初のポケモン", START, 0),
            e("店/店1/薬A", ("買わない", ("数", 3), "買えるだけ"), 0),
            e("店/店1/玉A", ("買わない", ("数", 2), "買えるだけ"), 0),
            e("並び/" + MINA, ("そのまま", "個体*"), 0),
            e("トレーナー/" + MINA, ("戦う", "避ける"), 0),
            e("野生/道1前/デルタ", wild, -1),   # 全滅の後の戻る道でも問われうる（区間 0 と 1）
            e("野生/道1後/デルタ", wild, -1),
            e("野生/道2遠/デルタ", wild, -1),   # 区間 2 の戻る道でも問われうる
            e("探す/草むら1", ("探さない", ("デルタ", LOOP_CAPS["探す"])), 0),
            e("並び/草むら1", ("そのまま", "個体*"), 0),
            e("鍛える/草むら1", ("上げない", ("レベル", 15)), 0),
            e("回復/町2", ("寄らない", "寄る"), 1),
            e("拾う/箱1", ("拾わない", "拾う"), 1),
            e("道具を使う/箱1の後/巻物A", ("使わない", "個体*"), 1),
            e("道/分かれ目1", ("近道", "遠回り"), 1),
            e("並び/" + KASHIRA, ("そのまま", "個体*"), 2),
            e("戦闘の手/野生/*", hand + ("ボール:玉A", "逃げる"), -1),
            e("戦闘の手/%s/*" % MINA, hand, 0),
            e("戦闘の手/%s/*" % MINB, hand, 1),
            e("戦闘の手/%s/*" % KASHIRA, hand, 2),
            e("次に出す/野生/*", ("個体*",), -1),
            e("次に出す/%s/*" % MINA, ("個体*",), 0),
            e("次に出す/%s/*" % MINB, ("個体*",), 1),
            e("次に出す/%s/*" % KASHIRA, ("個体*",), 2),
            e("技を覚える/*", ("覚えない", "忘れる:*"), -1),
            e("進化/*", ("させる", "止める"), -1),
        )
        enables = (   # 気づいた物だけでよい
            Enable("店/店1/玉A", "数", "探す/草むら1", "デルタ"),
            Enable("店/店1/玉A", "買えるだけ", "探す/草むら1", "デルタ"),
            Enable("店/店1/玉A", "数", "野生/道1前/デルタ", "捕まえる"),
            Enable("店/店1/玉A", "数", "戦闘の手/野生/*", "ボール:玉A"),
            Enable("店/店1/薬A", "数", "戦闘の手/%s/*" % KASHIRA, "道具:薬A"),
            Enable("店/店1/薬A", "買えるだけ", "戦闘の手/%s/*" % KASHIRA, "道具:薬A"),
            Enable("探す/草むら1", "デルタ", "並び/草むら1", "個体*"),
            Enable("野生/道1前/デルタ", "捕まえる", "並び/草むら1", "個体*"),
            Enable("探す/草むら1", "デルタ", "並び/" + KASHIRA, "個体*"),
            Enable("探す/草むら1", "デルタ", "戦闘の手/%s/*" % KASHIRA, "入れ替え:個体*"),
            Enable("拾う/箱1", "拾う", "道具を使う/箱1の後/巻物A", "個体*"),
            Enable("道具を使う/箱1の後/巻物A", "個体*", "戦闘の手/%s/*" % KASHIRA, "技:技ニ"),
        )
        return entries, enables

    def key_text(self, key):
        parts = key.split("/")
        if parts[0] == "戦闘の手":
            return "%s との戦闘で、相手が %s、自分が %s のとき" % (parts[1], parts[2], _who(parts[3]))
        if len(parts) == 1:
            return "%s を選ぶ画面で" % parts[0]
        return "%s（%s）で" % (parts[0], "・".join(_who(p) for p in parts[1:]))

    def option_text(self, key, option, n=0):
        kind = key.split("/")[0]
        if n:
            return {"店": "%d 個になるまで買う" % n, "鍛える": "先頭のレベルが %d になるまで戦う" % n}.get(
                kind, "%s を捕まえるか、出会いが %d 回になるまで探す" % (option, n))
        if option.startswith("入れ替え:"):
            return "%s に入れ替える" % _who(option[5:])
        if option.startswith("個体"):
            return _who(option)
        return option
