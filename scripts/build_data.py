#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Build the multi-book vocabulary dataset for 词境 · WordFlow.
Sources:
  - kajweb/dict (Apache-2.0) CET4 / CET6 / KaoYan / IELTS / TOEFL / TEM4 / TEM8 word books
  - ECDICT (MIT) for coverage completion, phonetics, frequency, definitions, form data and exam tags
"""
import csv, json, re, os, sys, time, collections, zipfile, hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "source_data"
EX = SRC / "extracted"
OUT = ROOT / "data"
OUT.mkdir(exist_ok=True)

TOKEN_RE = re.compile(r"[A-Za-z]+(?:['’\-][A-Za-z]+)*")
CN_RE = re.compile(r"[\u4e00-\u9fff]")

# Each book: id / Chinese name / exam code / description / ECDICT tag / ordered source files.
# File order is also the priority order for definitions, phonetics, phrases and related words.
BOOK_DEFS = [
    {
        "id": "cet4", "name": "四级", "short": "CET-4", "full": "大学英语四级", "en": "CET-4",
        "desc": "大学英语四级考试 · 四级完整词库", "tag": "cet4",
        "files": [("b3", "CET4_3.json"), ("l2", "CET4luan_2.json"), ("l1", "CET4luan_1.json"), ("b1", "CET4_1.json")],
    },
    {
        "id": "cet6", "name": "六级", "short": "CET-6", "full": "大学英语六级", "en": "CET-6",
        "desc": "大学英语六级考试 · 六级完整词库", "tag": "cet6",
        "files": [("c6_3", "CET6_3.json"), ("c6_2", "CET6_2.json"), ("c6_1", "CET6_1.json"), ("c6_l1", "CET6luan_1.json")],
    },
    {
        "id": "ky", "name": "考研", "short": "考研", "full": "考研英语", "en": "KAOYAN",
        "desc": "考研英语一 / 二 · 考研大纲词汇", "tag": "ky",
        "files": [("ky_2", "KaoYan_2.json"), ("ky_3", "KaoYan_3.json"), ("ky_1", "KaoYan_1.json")],
    },
    {
        "id": "ielts", "name": "雅思", "short": "IELTS", "full": "雅思 IELTS", "en": "IELTS",
        "desc": "雅思考试 · 核心与高频词汇", "tag": "ielts",
        "files": [("ie_3", "IELTS_3.json"), ("ie_2", "IELTS_2.json")],
    },
    {
        "id": "toefl", "name": "托福", "short": "TOEFL", "full": "托福 TOEFL", "en": "TOEFL",
        "desc": "托福 iBT · 学术词汇与高频词", "tag": "toefl",
        "files": [("tf_2", "TOEFL_2.json"), ("tf_3", "TOEFL_3.json")],
    },
    {
        "id": "tem4", "name": "专四", "short": "TEM-4", "full": "英语专业四级", "en": "TEM-4",
        "desc": "英语专业四级 · 专四词汇", "tag": None,
        "files": [("t4_2", "Level4_2.json"), ("t4_1", "Level4_1.json")],
    },
    {
        "id": "tem8", "name": "专八", "short": "TEM-8", "full": "英语专业八级", "en": "TEM-8",
        "desc": "英语专业八级 · 专八词汇", "tag": None,
        "files": [("t8_2", "Level8_2.json"), ("t8_1", "Level8_1.json")],
    },
]
BOOK_FILES = []
for _b in BOOK_DEFS:
    for _c, _f in _b["files"]:
        BOOK_FILES.append((_c, _f))
# Extra books used ONLY as sentence sources (their words are not added to selectable books).
EXTRA_SOURCE_FILES = [
    ("gre_2", "GRE_2.json"), ("gre_3", "GRE_3.json"),
    ("t8_l2", "Level8luan_2.json"), ("t4_l2", "Level4luan_2.json"),
    ("ie_l2", "IELTSluan_2.json"), ("ky_l1", "KaoYanluan_1.json"),
    ("c4_2", "CET4_2.json"),
]
ALL_SOURCE_FILES = BOOK_FILES + EXTRA_SOURCE_FILES
SOURCE_PRIORITY = [c for c, _ in ALL_SOURCE_FILES]
DEF_PRIORITY = [c for c, _ in BOOK_FILES]
EXCLUDE_WORDS = {"b.c.", "i.e.", "p.m.", "reservior", "uptodate"}


POS_MAP = {
    "a.": "adj.", "a": "adj.", "adj.": "adj.", "adj": "adj.",
    "ad.": "adv.", "ad": "adv.", "adv.": "adv.", "adv": "adv.",
    "n.": "n.", "n": "n.", "v.": "v.", "v": "v.",
    "vt.": "vt.", "vt": "vt.", "vi.": "vi.", "vi": "vi.",
    "prep.": "prep.", "prep": "prep.", "conj.": "conj.", "conj": "conj.",
    "pron.": "pron.", "pron": "pron.", "num.": "num.", "num": "num.",
    "art.": "art.", "art": "art.", "int.": "int.", "interj.": "interj.",
    "aux.": "aux.", "abbr.": "abbr.", "pl.": "pl.", "modal.": "modal.",
}

# Manual definitions for high-frequency function words that the CET word books omit.
MANUAL_GLOSS = {
    "the": ("art. 这；那（定冠词，表示特指）", "basic"),
    "to": ("prep. 向；到；对于｜不定式符号（如 to go）", "basic"),
    "you": ("pron. 你；你们", "basic"),
    "she": ("pron. 她", "basic"),
    "an": ("art. 一（个）（用于元音音素前）", "basic"),
    "with": ("prep. 和……一起；带有；用", "basic"),
    "that": ("pron. 那；那个｜conj. （引导从句）", "basic"),
    "we": ("pron. 我们", "basic"),
    "they": ("pron. 他们；她们；它们", "basic"),
    "your": ("pron. 你的；你们的", "basic"),
    "will": ("modal. 将；会；愿意｜n. 意志；意愿", "basic"),
    "this": ("pron. 这；这个", "basic"),
    "their": ("pron. 他们的；她们的；它们的", "basic"),
    "there": ("adv. 在那里；到那里｜存在句引导词（there is）", "basic"),
    "very": ("adv. 非常；很", "basic"),
    "when": ("adv. 什么时候｜conj. 当……时", "basic"),
    "what": ("pron. 什么；……的事物", "basic"),
    "up": ("adv. 向上；起来｜prep. 向……上", "basic"),
    "some": ("det. 一些；某些｜pron. 一些", "basic"),
    "two": ("num. 二；两个", "basic"),
    "would": ("modal. 将会；愿意（will 的过去式）", "basic"),
    "who": ("pron. 谁；……的人", "basic"),
    "so": ("adv. 如此；这么｜conj. 因此；所以", "basic"),
    "us": ("pron. 我们（宾格）", "basic"),
    "should": ("modal. 应该；应当", "basic"),
    "than": ("conj. / prep. 比；比……更", "basic"),
    "them": ("pron. 他们；她们；它们（宾格）", "basic"),
    "these": ("pron. 这些", "basic"),
    "which": ("pron. 哪一个；……的那些｜det. 哪个", "basic"),
    "doesn't": ("do not 的缩写：不；不做", "basic"),
    "don't": ("do not 的缩写：不；不要", "basic"),
    "didn't": ("did not 的缩写：没有；没做", "basic"),
    "won't": ("will not 的缩写：不会；不愿意", "basic"),
    "can't": ("cannot 的缩写：不能；不会", "basic"),
    "couldn't": ("could not 的缩写：不能；没能", "basic"),
    "shouldn't": ("should not 的缩写：不应该", "basic"),
    "wouldn't": ("would not 的缩写：不会；不愿意", "basic"),
    "isn't": ("is not 的缩写：不是", "basic"),
    "aren't": ("are not 的缩写：不是", "basic"),
    "wasn't": ("was not 的缩写：不是；没有", "basic"),
    "weren't": ("were not 的缩写：不是；没有", "basic"),
    "haven't": ("have not 的缩写：还没有", "basic"),
    "hasn't": ("has not 的缩写：还没有", "basic"),
    "hadn't": ("had not 的缩写：还没有；当时没有", "basic"),
    "mustn't": ("must not 的缩写：禁止；不允许", "basic"),
    "needn't": ("need not 的缩写：不必", "basic"),
    "i'm": ("I am 的缩写：我是", "basic"),
    "i've": ("I have 的缩写：我已经……", "basic"),
    "i'll": ("I will 的缩写：我将……", "basic"),
    "i'd": ("I would / I had 的缩写", "basic"),
    "you're": ("you are 的缩写：你是；你们是", "basic"),
    "you've": ("you have 的缩写：你已经……", "basic"),
    "you'll": ("you will 的缩写：你将会……", "basic"),
    "you'd": ("you would / you had 的缩写", "basic"),
    "he's": ("he is / he has 的缩写", "basic"),
    "she's": ("she is / she has 的缩写", "basic"),
    "it's": ("it is / it has 的缩写", "basic"),
    "that's": ("that is / that has 的缩写：那是", "basic"),
    "there's": ("there is / there has 的缩写：有", "basic"),
    "what's": ("what is / what has 的缩写：是什么", "basic"),
    "who's": ("who is / who has 的缩写：是谁", "basic"),
    "we're": ("we are 的缩写：我们是", "basic"),
    "we've": ("we have 的缩写：我们已经……", "basic"),
    "we'll": ("we will 的缩写：我们将会……", "basic"),
    "they're": ("they are 的缩写：他们是", "basic"),
    "they've": ("they have 的缩写：他们已经……", "basic"),
    "they'll": ("they will 的缩写：他们将会……", "basic"),
    "let's": ("let us 的缩写：让我们……", "basic"),
    "cannot": ("can not 的合写：不能；不会", "basic"),
    "etc": ("abbr. 等等（et cetera 的缩写）", "basic"),
    "s": ("（名词所有格或 is/has 的缩写形式）", "basic"),
}

IRREG_RAW = {
    'be': 'am is are was were been being', 'have': 'has had having', 'do': 'does did done doing',
    'go': 'goes went gone going', 'say': 'says said saying', 'make': 'makes made making',
    'take': 'takes took taken taking', 'come': 'comes came coming', 'see': 'sees saw seen seeing',
    'know': 'knows knew known knowing', 'get': 'gets got gotten getting', 'give': 'gives gave given giving',
    'find': 'finds found finding', 'think': 'thinks thought thinking', 'tell': 'tells told telling',
    'become': 'becomes became becoming', 'leave': 'leaves left leaving', 'feel': 'feels felt feeling',
    'put': 'puts putting', 'bring': 'brings brought bringing', 'begin': 'begins began begun beginning',
    'keep': 'keeps kept keeping', 'hold': 'holds held holding', 'write': 'writes wrote written writing',
    'stand': 'stands stood standing', 'hear': 'hears heard hearing', 'let': 'lets letting',
    'mean': 'means meant meaning', 'meet': 'meets met meeting', 'pay': 'pays paid paying',
    'run': 'runs ran running', 'sit': 'sits sat sitting', 'speak': 'speaks spoke spoken speaking',
    'lead': 'leads led leading', 'read': 'reads reading', 'grow': 'grows grew grown growing',
    'lose': 'loses lost losing', 'fall': 'falls fell fallen falling', 'send': 'sends sent sending',
    'build': 'builds built building', 'understand': 'understands understood understanding',
    'draw': 'draws drew drawn drawing', 'break': 'breaks broke broken breaking', 'spend': 'spends spent spending',
    'cut': 'cuts cutting', 'rise': 'rises rose risen rising', 'drive': 'drives drove driven driving',
    'buy': 'buys bought buying', 'wear': 'wears wore worn wearing', 'choose': 'chooses chose chosen choosing',
    'seek': 'seeks sought seeking', 'throw': 'throws threw thrown throwing', 'catch': 'catches caught catching',
    'deal': 'deals dealt dealing', 'win': 'wins won winning', 'forget': 'forgets forgot forgotten forgetting',
    'lay': 'lays laid laying', 'sell': 'sells sold selling', 'fight': 'fights fought fighting',
    'teach': 'teaches taught teaching', 'eat': 'eats ate eaten eating', 'drink': 'drinks drank drunk drinking',
    'sing': 'sings sang sung singing', 'swim': 'swims swam swum swimming', 'fly': 'flies flew flown flying',
    'sleep': 'sleeps slept sleeping', 'wake': 'wakes woke woken waking', 'hide': 'hides hid hidden hiding',
    'ride': 'rides rode ridden riding', 'ring': 'rings rang rung ringing', 'shake': 'shakes shook shaken shaking',
    'sink': 'sinks sank sunk sinking', 'steal': 'steals stole stolen stealing', 'stick': 'sticks stuck sticking',
    'strike': 'strikes struck striking', 'swear': 'swears swore sworn swearing', 'sweep': 'sweeps swept sweeping',
    'tear': 'tears tore torn tearing', 'show': 'shows shown showing', 'mistake': 'mistakes mistook mistaken mistaking',
    'undertake': 'undertakes undertook undertaken undertaking', 'withdraw': 'withdraws withdrew withdrawn withdrawing',
    'overcome': 'overcomes overcame overcoming', 'forgive': 'forgives forgave forgiven forgiving',
    'freeze': 'freezes froze frozen freezing', 'lie': 'lies lay lain lying', 'hang': 'hangs hung hanging',
    'bear': 'bears bore borne born bearing', 'beat': 'beats beaten beating', 'bend': 'bends bent bending',
    'bind': 'binds bound binding', 'bite': 'bites bit bitten biting', 'blow': 'blows blew blown blowing',
    'breed': 'breeds bred breeding', 'burst': 'bursts bursting', 'cast': 'casts casting', 'cling': 'clings clung clinging',
    'creep': 'creeps crept creeping', 'dig': 'digs dug digging', 'feed': 'feeds fed feeding', 'flee': 'flees fled fleeing',
    'forbid': 'forbids forbade forbidden forbidding', 'hit': 'hits hitting', 'hurt': 'hurts hurting',
    'kneel': 'kneels knelt kneeling', 'lend': 'lends lent lending', 'light': 'lights lit lighting', 'quit': 'quits quitting',
    'shine': 'shines shone shining', 'shoot': 'shoots shot shooting', 'shrink': 'shrinks shrank shrunk shrinking',
    'shut': 'shuts shutting', 'slide': 'slides slid sliding', 'smell': 'smells smelt smelling', 'speed': 'speeds sped speeding',
    'spread': 'spreads spreading', 'spring': 'springs sprang sprung springing', 'spin': 'spins spun spinning',
    'spit': 'spits spat spitting', 'split': 'splits splitting', 'spoil': 'spoils spoilt spoiling',
    'sting': 'stings stung stinging', 'strive': 'strives strove striven striving', 'swing': 'swings swung swinging',
    'weave': 'weaves wove woven weaving', 'weep': 'weeps wept weeping', 'wind': 'winds wound winding',
    'withstand': 'withstands withstood withstanding', 'arise': 'arises arose arisen arising', 'awake': 'awakes awoke awoken awaking',
    'withhold': 'withholds withheld withholding', 'wring': 'wrings wrung wringing',
    'prove': 'proves proved proven proving', 'sew': 'sews sewed sewn sewing',
    'sow': 'sows sowed sown sowing', 'swell': 'swells swelled swollen swelling', 'mow': 'mows mowed mown mowing',
    'rid': 'rids ridding', 'set': 'sets setting', 'upset': 'upsets upsetting', 'shed': 'sheds shedding',
    'cost': 'costs costing', 'spell': 'spells spelt spelling', 'burn': 'burns burnt burning', 'learn': 'learns learnt learning',
    'dream': 'dreams dreamt dreaming', 'lean': 'leans leant leaning', 'leap': 'leaps leapt leaping',
}
IRREG_PLURAL = {
    'children': 'child', 'men': 'man', 'women': 'woman', 'feet': 'foot', 'teeth': 'tooth', 'mice': 'mouse',
    'geese': 'goose', 'phenomena': 'phenomenon', 'criteria': 'criterion', 'media': 'medium',
    'bacteria': 'bacterium', 'analyses': 'analysis', 'crises': 'crisis', 'theses': 'thesis',
    'indices': 'index', 'lives': 'life', 'leaves': 'leaf', 'knives': 'knife', 'wives': 'wife',
    'shelves': 'shelf', 'wolves': 'wolf', 'halves': 'half', 'selves': 'self', 'thieves': 'thief',
}
IRREG = {}
for _base, _forms in IRREG_RAW.items():
    for _f in _forms.split():
        if _f != _base:
            IRREG.setdefault(_f, _base)
IRREG.update(IRREG_PLURAL)

CODE_LABEL = {
    'p': '过去式', 'd': '过去分词', 'i': '现在分词', '3': '第三人称单数', 's': '复数',
    'r': '比较级', 't': '最高级', 'dp': '过去式/过去分词', 'pd': '过去式/过去分词',
    's3': '复数/第三人称单数', '3s': '复数/第三人称单数',
}


def load_jsonl(path):
    out = []
    with open(path, encoding='utf-8') as fh:
        for line in fh:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


def get_content(entry):
    return entry['content']['word']['content']


def clean_spaces(s):
    s = (s or '').replace('\u00a0', ' ').replace('\u3000', ' ')
    s = re.sub(r'\s+', ' ', s).strip()
    return s


def clean_cn(s):
    s = clean_spaces(s)
    s = re.sub(r'\[[^\]]*\]', '', s)
    s = re.sub(r'^[…\.\s]+', '', s)
    s = re.sub(r'\s*([，。；：、！？（）])\s*', r'\1', s)
    s = s.replace('；', '；').strip(' ；，,')
    return s


def norm_pos(p):
    p = (p or '').strip().lower()
    if not p:
        return ''
    if '&' in p:
        parts = [norm_pos(x) for x in p.split('&')]
        parts = ['v.' if x in ('vt.', 'vi.') else x for x in parts if x]
        out = []
        for x in parts:
            if x not in out:
                out.append(x)
        return '/'.join(out)
    if p in POS_MAP:
        return POS_MAP[p]
    if p + '.' in POS_MAP:
        return POS_MAP[p + '.']
    return p.rstrip('.') + '.'


def clean_phon(p):
    if not p:
        return ''
    p = clean_spaces(p).strip('/[] ')
    p = p.replace('ә', 'ə').replace('’', "'")
    p = re.sub(r'^[,]+', 'ˌ', p)
    p = p.replace(',', 'ˌ').replace("'", 'ˈ').replace(':', 'ː')
    p = re.sub(r'\[[^\]]*\]', '', p).strip()
    # drop alternative pronunciations after semicolon
    p = p.split(';')[0].strip()
    return p


def clean_sentence(s):
    s = clean_spaces(s)
    s = s.replace('’', "'").replace('‘', "'").replace('“', '"').replace('”', '"')
    s = re.sub(r'^\.\.\.+|\.\.\.+$', '', s).strip()
    s = re.sub(r'^[-–—]\s*', '', s).strip()
    return s


def good_sentence(s, min_tokens=4, max_tokens=20):
    if not s or len(s) < 18 or len(s) > 130:
        return False
    if CN_RE.search(s):
        return False
    if any(x in s for x in ['<', '>', '=', '...', '…', 'http', '[', ']', '{', '}', '|', '\\', '/', '&', '*', '#', '@', '~']):
        return False
    if re.search(r'\d', s):
        return False
    if not re.match(r'^["(]?[A-Z]', s):
        return False
    if not re.search(r'[.?!]["\')]?$', s):
        return False
    toks = TOKEN_RE.findall(s)
    if len(toks) < min_tokens or len(toks) > max_tokens:
        return False
    if sum(1 for t in toks if len(t) >= 2) < 3:
        return False
    return True


def clean_trans_line(line):
    line = clean_spaces(line)
    line = re.sub(r'^\[[^\]]*\]\s*', '', line)
    line = line.replace(', ', '，').replace(',', '，')
    line = re.sub(r'\s*([，；：、（）])\s*', r'\1', line)
    line = re.sub(r'[。.]$', '', line)
    return line.strip(' ；，')


def parse_ecdict_defs(translation):
    """Return list of 'pos text' strings."""
    lines = []
    raw_text = (translation or '').replace('\\n', '\n').replace('\r', '\n')
    for raw in raw_text.split('\n'):
        raw = clean_spaces(raw)
        if not raw or raw.startswith('['):
            continue
        m = re.match(r'^([a-zA-Z]{1,6}\.)\s*(.*)$', raw)
        if m:
            pos = norm_pos(m.group(1))
            txt = clean_trans_line(m.group(2))
        else:
            pos, txt = '释义', clean_trans_line(raw)
        if not txt:
            continue
        # trim very long definitions: keep at most 5 comma-separated senses and ~46 chars
        parts = txt.split('；')
        kept = []
        for part in parts:
            segs = part.split('，')
            kept.append('，'.join(segs[:5]))
        txt = '；'.join(kept)
        if len(txt) > 52:
            cut = txt[:52]
            # cut at last separator
            pos_cut = max(cut.rfind('；'), cut.rfind('，'))
            txt = cut[:pos_cut] if pos_cut > 18 else cut
        lines.append(f'{pos} {txt}')
    # dedupe, limit
    out = []
    seen = set()
    for ln in lines:
        if ln not in seen:
            seen.add(ln)
            out.append(ln)
    return out[:3]


# ---------------- Load dictionaries ----------------
print('Loading word books...')
books = {}
for code, fname in ALL_SOURCE_FILES:
    path = EX / fname
    if not path.exists():
        raise FileNotFoundError(f'Missing extracted book {path}')
    books[code] = load_jsonl(path)
    print(f'  {fname}: {len(books[code])} entries')

# Merge every book into a per-word content pool; a word shared by several books keeps all its entries.
contents_by_word = collections.OrderedDict()
raw_display = {}
book_headwords = {b['id']: set() for b in BOOK_DEFS}
code_to_book = {code: b['id'] for b in BOOK_DEFS for code, _ in b['files']}
VALID_WL_RE = re.compile(r"^[a-z][a-z'\-]*$")
for code, _ in ALL_SOURCE_FILES:
    bid = code_to_book.get(code)
    for entry in books[code]:
        hw = entry['headWord'].strip()
        wl = hw.lower()
        if wl in EXCLUDE_WORDS or not VALID_WL_RE.fullmatch(wl):
            continue
        if bid:
            book_headwords[bid].add(wl)
        if wl not in contents_by_word:
            contents_by_word[wl] = {}
            raw_display[wl] = hw
        if code not in contents_by_word[wl]:
            contents_by_word[wl][code] = get_content(entry)
books = None
print(f'  merged books: {len(contents_by_word)} unique headwords')

# Auto-generated fallback frames for words without any usable corpus sentence.
# Every non-target token in these frames is covered by ECDICT / basic gloss, so clicking still works.
AUTO_FRAMES = [
    ('The teacher wrote the word "{w}" on the board and explained what it means.', '老师在黑板上写下 “{w}” 这个词，并解释了它的含义。'),
    ('She used the word "{w}" in her report to make her idea clear.', '她在报告里用到了 “{w}” 这个词，让自己的观点更清楚。'),
    ('We learned the word "{w}" today and read it in a short sentence.', '我们今天学了 “{w}” 这个词，并在一个短句里读了它。'),
]

# Collect candidate tokens from every dictionary sentence (for selective ECDICT loading).
print('Scanning candidate sentences...')
candidate_tokens = set()
raw_sentences = []  # (sentence, cn, origin, source_code, hw)
raw_sent_seen = set()
for hw, contents in contents_by_word.items():
    for code in SOURCE_PRIORITY:
        c = contents.get(code)
        if not c:
            continue
        for s in c.get('sentence', {}).get('sentences', []) or []:
            text = clean_sentence(s.get('sContent', ''))
            cn = clean_cn(s.get('sCn', ''))
            if text and text not in raw_sent_seen:
                raw_sent_seen.add(text)
                raw_sentences.append((text, cn, 'dict', code, hw))
                for tok in TOKEN_RE.findall(text):
                    candidate_tokens.add(tok.lower().replace('’', "'"))
print(f'  raw dict sentences: {len(raw_sentences)}, unique tokens: {len(candidate_tokens)}')
# include tokens from hand-written / auto-generated fallback examples so ECDICT definitions load for them
from manual_examples import EXTRA_EXAMPLES
for _en, _cn in EXTRA_EXAMPLES.values():
    for _tok in TOKEN_RE.findall(_en):
        candidate_tokens.add(_tok.lower().replace('’', "'"))
for _en, _cn in AUTO_FRAMES:
    for _tok in TOKEN_RE.findall(_en.replace('{w}', '')):
        candidate_tokens.add(_tok.lower().replace('’', "'"))

# ECDICT
print('Loading ECDICT (selective)...')
csv.field_size_limit(20_000_000)
ecd_ci = {}             # lower word -> row subset dict
ecd_tag_sets = {b['id']: set() for b in BOOK_DEFS if b['tag']}   # book id -> words carrying its ECDICT tag
TAG_TO_BOOK = {b['tag']: b['id'] for b in BOOK_DEFS if b['tag']}
KEEP_TAGS = set(TAG_TO_BOOK) | {'zk', 'gk'}
form_reverse = {}       # form -> (base, codes) from exchange "0:"
forward_forms = collections.defaultdict(list)  # base -> [(form, label)]
with open(SRC / 'ecdict.csv', encoding='utf-8', newline='') as fh:
    for row in csv.DictReader(fh):
        w = row['word'].strip()
        wl = w.lower()
        tags = (row.get('tag') or '').split()
        ex = row.get('exchange') or ''
        valid = bool(VALID_WL_RE.fullmatch(wl))
        keep = (wl in candidate_tokens) or (wl in contents_by_word) or any(t in KEEP_TAGS for t in tags)
        if ex:
            d = {}
            for part in ex.split('/'):
                if ':' in part:
                    k, v = part.split(':', 1)
                    d[k] = v
            base0 = (d.get('0') or '').lower()
            if '0' in d and base0:
                form_reverse.setdefault(wl, (base0, d.get('1', '')))
        if not keep:
            continue
        rec = {
            'word': w, 'lower': wl, 'phonetic': row.get('phonetic') or '',
            'translation': row.get('translation') or '', 'tag': tags,
            'frq': int(row.get('frq') or 0), 'bnc': int(row.get('bnc') or 0),
            'collins': row.get('collins') or '', 'oxford': row.get('oxford') or '',
            'exchange': ex,
        }
        if wl not in ecd_ci:
            ecd_ci[wl] = rec
        if valid:
            for t in tags:
                bid = TAG_TO_BOOK.get(t)
                if bid and wl not in EXCLUDE_WORDS:
                    ecd_tag_sets[bid].add(wl)
        # forward forms from exchange for every kept row
        if ex:
            d = {}
            for part in ex.split('/'):
                if ':' in part:
                    k, v = part.split(':', 1)
                    d[k] = v.lower()
            for k in ('p', 'd', 'i', '3', 's', 'r', 't'):
                if k in d and d[k]:
                    label = CODE_LABEL.get(k, k)
                    forward_forms[wl].append((d[k], label))
print(f'  ECDICT kept rows: {len(ecd_ci)}; tag counts: ' + ', '.join(f'{b["id"]}={len(ecd_tag_sets[b["id"]])}' for b in BOOK_DEFS if b['tag']))

# Per-book word sets = kajweb book headwords + ECDICT exam tag words (minus exclusions)
book_sets = {}
for b in BOOK_DEFS:
    bid = b['id']
    s = set(book_headwords.get(bid, set())) | set(ecd_tag_sets.get(bid, set()))
    s = {w for w in s if w not in EXCLUDE_WORDS and VALID_WL_RE.fullmatch(w)}
    book_sets[bid] = s

# Master list = union of all books. Preserve order: words from books first, then ECDICT-only words.
master = collections.OrderedDict()
for wl, contents in contents_by_word.items():
    if not any(wl in book_sets[b['id']] for b in BOOK_DEFS):
        continue
    master[wl] = {'lower': wl, 'display': raw_display.get(wl, wl), 'contents': contents, 'from_ecd': False}
for b in BOOK_DEFS:
    for wl in sorted(book_sets[b['id']]):
        if wl in master:
            continue
        rec = ecd_ci.get(wl)
        if not rec:
            continue
        master[wl] = {'lower': wl, 'display': rec['word'] if rec['word'].islower() else wl,
                      'contents': {}, 'from_ecd': True, 'ecd': rec}
word_books = collections.OrderedDict()
for wl in master:
    word_books[wl] = [b['id'] for b in BOOK_DEFS if wl in book_sets[b['id']]]
print(f'  master words: {len(master)} (with book content {sum(1 for x in master.values() if not x["from_ecd"])}, ECDICT-only {sum(1 for x in master.values() if x["from_ecd"])})')
for b in BOOK_DEFS:
    bid = b['id']
    print(f'  book {bid}: {len(book_sets[bid])} words')
CET_SET = set(master.keys())
ALL_SET = CET_SET
CET4_SET = book_sets['cet4']
BOOK_IDS = [b['id'] for b in BOOK_DEFS]
FOCUS_ORDER = ['cet4', 'cet6', 'ky', 'ielts', 'toefl', 'tem4', 'tem8']

# Build form map from ECDICT exchanges + irregular table
FORM_MAP = {}  # form -> (base, label)
for form, (base, codes) in form_reverse.items():
    if form != base:
        label = CODE_LABEL.get(codes, '词形变化')
        FORM_MAP.setdefault(form, (base, label))
for wl in CET_SET:
    rec = ecd_ci.get(wl)
    if rec and rec.get('exchange'):
        d = {}
        for part in rec['exchange'].split('/'):
            if ':' in part:
                k, v = part.split(':', 1)
                d[k] = v.lower()
        for k in ('p', 'd', 'i', '3', 's', 'r', 't'):
            if k in d and d[k] and d[k] != wl:
                FORM_MAP.setdefault(d[k], (wl, CODE_LABEL.get(k, '词形变化')))
for form, base in IRREG.items():
    if base in CET_SET or base in ecd_ci:
        FORM_MAP.setdefault(form, (base, '不规则变化'))
# also use all kept rows forward forms (basic words)
for base, pairs in forward_forms.items():
    if base in CET_SET:
        continue
    for form, label in pairs:
        if form != base:
            FORM_MAP.setdefault(form, (base, label))

# ECDICT has a handful of bad reverse exchanges (e.g. "hailed" pointing at the typo headword "heild").
FORM_MAP['hailed'] = ('hail', '过去式/过去分词')
BASIC_TAGS = {'zk', 'gk'}


def rule_candidates(t):
    out = []
    def add(x):
        if x and x not in out and len(x) >= 2:
            out.append(x)
    if t.endswith('ies') and len(t) > 4:
        add(t[:-3] + 'y')
    if t.endswith('ves') and len(t) > 4:
        add(t[:-3] + 'f'); add(t[:-3] + 'fe'); add(t[:-3] + 've')
    if re.search(r'(s|x|z|ch|sh|o)es$', t):
        add(t[:-2])
    if t.endswith('s') and not t.endswith('ss') and len(t) > 3:
        add(t[:-1])
    if t.endswith('ied') and len(t) > 4:
        add(t[:-3] + 'y')
    if t.endswith('ed') and len(t) > 3:
        add(t[:-2]); add(t[:-1]); add(t[:-2] + 'e')
        if len(t) > 4 and t[-3] == t[-4]:
            add(t[:-3])
    if t.endswith('ing') and len(t) > 4:
        add(t[:-3]); add(t[:-3] + 'e')
        if len(t) > 5 and t[-4] == t[-5]:
            add(t[:-4])
        if t.endswith('ying'):
            add(t[:-4] + 'ie')
    if t.endswith('ier') and len(t) > 4:
        add(t[:-3] + 'y')
    if t.endswith('iest') and len(t) > 5:
        add(t[:-4] + 'y')
    if t.endswith('er') and len(t) > 3:
        add(t[:-2]); add(t[:-1])
        if len(t) > 4 and t[-3] == t[-4]:
            add(t[:-3])
    if t.endswith('est') and len(t) > 4:
        add(t[:-3]); add(t[:-2])
        if len(t) > 5 and t[-4] == t[-5]:
            add(t[:-4])
    if t.endswith('ily') and len(t) > 4:
        add(t[:-3] + 'y')
    if t.endswith('ally') and len(t) > 5:
        add(t[:-4]); add(t[:-4] + 'al')
    if t.endswith('bly') and len(t) > 4:
        add(t[:-3] + 'ble')
    if t.endswith('ly') and len(t) > 3:
        add(t[:-2]); add(t[:-2] + 'le'); add(t[:-1])
        if t.endswith('lly'):
            add(t[:-2])
        if t.endswith('ily'):
            add(t[:-3] + 'y')
    return out


def ecd_label(base, form):
    if base in MANUAL_GLOSS:
        return '词形变化'
    rec = ecd_ci.get(base)
    if rec and rec.get('exchange'):
        for part in rec['exchange'].split('/'):
            if ':' in part:
                k, v = part.split(':', 1)
                if v.lower() == form:
                    return CODE_LABEL.get(k, '词形变化')
    return '词形变化'


def resolve_token(tok, allow_rule=True):
    """Return dict(base, cat, label, proper) where cat in cet/basic/other."""
    t = tok.lower().replace('’', "'")
    # possessive
    if t.endswith("'s") and len(t) > 3:
        b = t[:-2]
        if b in CET_SET:
            return {'base': b, 'cat': 'cet', 'label': '所有格', 'proper': False}
        if b in MANUAL_GLOSS or b in ecd_ci:
            return {'base': b, 'cat': 'basic' if (b in MANUAL_GLOSS or 'zk' in ecd_ci.get(b, {}).get('tag', []) or 'gk' in ecd_ci.get(b, {}).get('tag', [])) else 'other', 'label': '所有格', 'proper': False}
    if t in CET_SET:
        return {'base': t, 'cat': 'cet', 'label': '', 'proper': False}
    if t in MANUAL_GLOSS:
        return {'base': t, 'cat': 'basic', 'label': '', 'proper': False}
    if t in FORM_MAP:
        base, label = FORM_MAP[t]
        if base in CET_SET:
            return {'base': base, 'cat': 'cet', 'label': label, 'proper': False}
        if base in MANUAL_GLOSS or base in ecd_ci:
            return {'base': base, 'cat': 'basic' if (base in MANUAL_GLOSS or any(x in ('zk', 'gk') for x in ecd_ci.get(base, {}).get('tag', []))) else 'other',
                    'label': label, 'proper': False}
    if t in ecd_ci:
        rec = ecd_ci[t]
        cat = 'basic' if any(x in BASIC_TAGS for x in rec['tag']) else 'other'
        return {'base': t, 'cat': cat, 'label': '', 'proper': False}
    if allow_rule:
        cands = []
        if t in IRREG:
            cands.append(IRREG[t])
        cands += rule_candidates(t)
        for c in cands:
            if c in CET_SET:
                return {'base': c, 'cat': 'cet', 'label': ecd_label(c, t) if c in ecd_ci else '词形变化', 'proper': False}
            if c in MANUAL_GLOSS or c in ecd_ci:
                cat = 'basic' if (c in MANUAL_GLOSS or any(x in BASIC_TAGS for x in ecd_ci.get(c, {}).get('tag', []))) else 'other'
                return {'base': c, 'cat': cat, 'label': ecd_label(c, t) if c in ecd_ci else '词形变化', 'proper': False}
    # proper noun heuristic handled by caller; fallback other
    return {'base': t, 'cat': 'other', 'label': '', 'proper': False}


# ---------------- Build individual word data ----------------
def collect_defs(contents, wl):
    """Combine Chinese definitions from multiple books; fallback to ECDICT."""
    lines = []  # (pos, text)
    def norm_key(s):
        return re.sub(r'[\s，；、。,.；;：:（）()]', '', s)
    for code in DEF_PRIORITY:
        c = contents.get(code)
        if not c:
            continue
        for item in c.get('trans', []) or []:
            pos = norm_pos(item.get('pos'))
            txt = re.sub(r'\[[^\]]*\]', '', clean_cn(item.get('tranCn', ''))).strip(' ；，')
            if not txt:
                continue
            nk = norm_key(txt)
            dup = False
            for i, (p0, t0) in enumerate(lines):
                n0 = norm_key(t0)
                if (nk == n0 or nk in n0) and pos == p0:
                    dup = True
                    break
                if n0 in nk and pos == p0 and len(txt) <= len(t0) + 16:
                    # New source has the same senses plus a little more detail: enrich the line.
                    lines[i] = (p0, txt)
                    dup = True
                    break
            if not dup:
                lines.append((pos, txt))
    if not lines:
        rec = ecd_ci.get(wl)
        if rec:
            for ln in parse_ecdict_defs(rec['translation']):
                if ' ' in ln:
                    p, t = ln.split(' ', 1)
                    lines.append((p, t))
    # Collapse noun/verb duplicates recorded under different source POS codes (e.g. adv. vs ad.).
    merged_lines = []
    for pos, txt in lines:
        nk = norm_key(txt)
        hit = False
        for i, (p0, t0) in enumerate(merged_lines):
            if p0 != pos:
                continue
            n0 = norm_key(t0)
            if nk == n0 or nk in n0 or n0 in nk:
                if len(txt) > len(t0):
                    merged_lines[i] = (pos, txt)
                hit = True
                break
        if not hit:
            merged_lines.append((pos, txt))
    lines = merged_lines
    # Merge repeated lines that share the same part of speech: split into atomic senses and
    # keep each sense once, so definitions like "n. 分析… / n. 分析…" collapse into one clean line.
    grouped = []
    for pos, txt in lines:
        segs = [s.strip(' {}') for s in re.split(r'[，,；;]', txt) if s.strip(' {}')]
        if not segs:
            continue
        found = None
        for g in grouped:
            if g[0] == pos:
                found = g
                break
        if found is None:
            grouped.append([pos, segs])
        else:
            existing = {norm_key(s) for s in found[1]}
            for s in segs:
                k = norm_key(s)
                if k and k not in existing:
                    found[1].append(s)
                    existing.add(k)
    lines = [(pos, '；'.join(segs)) for pos, segs in grouped]
    # limit
    final = []
    total = 0
    for pos, txt in lines:
        if len(final) >= 3:
            break
        if len(txt) > 56:
            cut = txt[:56]
            k = max(cut.rfind('；'), cut.rfind('，'))
            txt = cut[:k] if k > 20 else cut
        add_len = len(txt) + len(pos) + 1
        if final and total + add_len > 118:
            continue
        final.append((pos or '释', txt))
        total += add_len
    return final


def collect_phrases(contents):
    out = []
    seen = set()
    for code in DEF_PRIORITY:
        c = contents.get(code)
        if not c:
            continue
        ph = c.get('phrase')
        if not isinstance(ph, dict):
            continue
        for item in ph.get('phrases', []) or []:
            en = clean_spaces(item.get('pContent', ''))
            cn = clean_cn(item.get('pCn', ''))
            if not en or not cn:
                continue
            key = en.lower()
            if key in seen or len(en) > 42 or len(cn) > 42:
                continue
            if CN_RE.search(en):
                continue
            seen.add(key)
            out.append([en, cn])
            if len(out) >= 4:
                return out
    return out


def collect_related(contents, wl):
    out = []
    seen = set()
    for code in DEF_PRIORITY:
        c = contents.get(code)
        if not c:
            continue
        rw = c.get('relWord')
        if not isinstance(rw, dict):
            continue
        for rel in rw.get('rels', []) or []:
            for item in rel.get('words', []) or []:
                w = clean_spaces(item.get('hwd', ''))
                t = clean_cn(item.get('tran', ''))
                if not w or not t or w.lower() in seen or w.lower() == wl:
                    continue
                if len(t) > 34:
                    t = t[:34]
                seen.add(w.lower())
                out.append([w, t])
                if len(out) >= 4:
                    return out
    return out


# Precompute sentence stats
print('Scoring candidate sentences...')
sentence_stats_cache = {}


def token_will_resolve(tok, r):
    t = tok.lower().replace('’', "'")
    if t in CET_SET or t in MANUAL_GLOSS:
        return True
    if t in FORM_MAP:
        base = FORM_MAP[t][0]
        if base in CET_SET or base in MANUAL_GLOSS or base in ecd_ci:
            return True
    b = r['base']
    if b in ecd_ci or b in MANUAL_GLOSS or b in CET_SET:
        return True
    # rule-based lemmatization candidates that land on a known word
    for c in rule_candidates(t):
        if c in CET_SET or c in ecd_ci or c in MANUAL_GLOSS:
            return True
    return False


def sentence_info(text):
    if text in sentence_stats_cache:
        return sentence_stats_cache[text]
    toks = TOKEN_RE.findall(text)
    n_cet = n_basic = n_other = n_proper = n_unknown = n_c4 = 0
    bases = []
    resolved = []
    for i, tok in enumerate(toks):
        is_cap = tok[0].isupper() and i > 0
        r = resolve_token(tok)
        r['proper'] = False
        ok = token_will_resolve(tok, r)
        if not ok:
            r['cat'] = 'unknown'
            n_unknown += 1
        elif r['cat'] == 'other' and is_cap:
            r['proper'] = True
            n_proper += 1
        elif r['cat'] == 'cet':
            n_cet += 1
        elif r['cat'] == 'basic':
            n_basic += 1
        else:
            n_other += 1
        bases.append(r['base'])
        if r['base'] in CET4_SET:
            n_c4 += 1
        resolved.append((tok, r))
    n_total = len(toks)
    book_counts = {bid: sum(1 for b in bases if b in book_sets[bid]) for bid in BOOK_IDS}
    info = {
        'text': text, 'tokens': toks, 'resolved': resolved, 'bases': set(bases), 'bases_list': bases,
        'book_counts': book_counts,
        'n_total': n_total, 'n_cet': n_cet, 'n_basic': n_basic, 'n_other': n_other,
        'n_proper': n_proper, 'n_unknown': n_unknown, 'n_c4': n_c4,
        'cet_ratio': (n_cet / n_total) if n_total else 0,
        'cet4_ratio': (n_c4 / n_total) if n_total else 0,
    }
    sentence_stats_cache[text] = info
    return info


def score_sentence(info, target, is_exam=False, focus_bid=None):
    n = info['n_total']
    if info['n_unknown'] > 0:
        return -1000.0
    other_penalty = info['n_other'] * 7.0 + info['n_proper'] * 2.0
    focus_ratio = (info['book_counts'].get(focus_bid, 0) / n) if (focus_bid and n) else info['cet_ratio']
    # Prefer sentences covered by the target book itself, then by the whole collection and by CET-4 words.
    score = focus_ratio * 12.0 + info['cet_ratio'] * 4.0 + info['cet4_ratio'] * 4.0 - other_penalty - abs(n - 11) * 0.22
    if any(t.lower().replace('’', "'") == target for t in info['tokens']):
        score += 2.8
    else:
        score -= 0.8
    if is_exam:
        score -= 3.5
    if n < 6:
        score -= 1.2
    return score


# Build pools: candidate sentences by target word (from book data)
direct_pool = collections.defaultdict(list)   # wl -> list of (text, cn, is_exam)
global_pool = collections.defaultdict(list)   # lemma -> list of (text, cn, is_exam)
exam_raw = []
for text, cn, origin, code, hw in raw_sentences:
    if not good_sentence(text):
        continue
    info = sentence_info(text)
    wl = hw.lower()
    direct_pool[wl].append((text, cn, False))
    for b in info['bases']:
        global_pool[b].append((text, cn, False))
# real exam sentences as fallback
def clean_exam_sentence(raw):
    s = clean_spaces(raw)
    s = s.replace('’', "'").replace('‘', "'").replace('“', '"').replace('”', '"')
    s = re.sub(r'^[\s.…]+', '', s)
    s = re.sub(r'[\s.…]+$', '', s)
    if not s:
        return ''
    # repair lowercase fragment start
    if s[0].islower():
        s = s[0].upper() + s[1:]
    if s.endswith(','):
        s = s[:-1] + '.'
    if not re.search(r'[.?!]["\')]?$', s):
        s += '.'
    return s

exam_seen = set()
for hw, contents in contents_by_word.items():
    for code in DEF_PRIORITY:
        c = contents.get(code)
        if not c:
            continue
        re_obj = c.get('realExamSentence')
        if not isinstance(re_obj, dict):
            continue
        for s in re_obj.get('sentences', []) or []:
            text = clean_exam_sentence(s.get('sContent', ''))
            if not text or text in exam_seen:
                continue
            if len(text) < 24 or len(text) > 150 or CN_RE.search(text):
                continue
            if any(x in text for x in ['<', '>', '=', '...', '…', 'http', '[', ']', '{', '}', '|', '\\', '/', '&', '*', '#', '@', '~']) or re.search(r'\d', text):
                continue
            toks = TOKEN_RE.findall(text)
            if len(toks) < 5 or len(toks) > 24:
                continue
            exam_seen.add(text)
            info = sentence_info(text)
            if info['n_unknown'] > 0:
                continue
            exam_raw.append((text, '', True, hw))
            for b in info['bases']:
                global_pool[b].append((text, '', True))
print(f'  usable dict sentences: {len(sentence_stats_cache) - len(exam_raw)}; usable exam sentences: {len(exam_raw)}')

# Deduplicate pools while preserving order
for key, pool in list(global_pool.items()):
    seen = set()
    uniq = []
    for text, cn, is_exam in pool:
        if text in seen:
            continue
        seen.add(text)
        uniq.append((text, cn, is_exam))
    global_pool[key] = uniq

# Manual template examples for words that have no usable corpus sentence.
# Each value: (English, Chinese). Tokens other than the headword are basic/CET words.
TEMPLATES = {
    'donkey': ('A donkey is a strong animal with long ears.', '驴是一种长着长耳朵的强壮动物。'),
    'microcomputer': ('A microcomputer is a small computer for one person to use.', '微型计算机是供一个人使用的小型计算机。'),
    'ox': ('An ox is a large and strong animal that works on a farm.', '牛是在农场干活的大型强壮动物。'),
    'guitar': ('She can play the guitar and sing many popular songs.', '她会弹吉他，还会唱很多流行歌曲。'),
    'mold': ('The green mold on the old bread is not safe to eat.', '旧面包上的绿色霉菌不能吃。'),
    'connexion': ('Today we usually spell connexion as connection.', '如今我们通常把 connexion 拼作 connection。'),
    'scary': ('The dark house looked scary to the young child.', '那幢黑漆漆的房子让小孩觉得很可怕。'),
    'advocator': ('She is a strong advocator of clean air and green parks.', '她是清洁空气和绿色公园的坚定倡导者。'),
    'avail': ('His help did not avail him when he lost the game.', '他输掉比赛时，别人的帮助也没能帮上忙。'),
    'impermanency': ('The story is about the impermanency of human life.', '这个故事讲的是人生的无常。'),
    'installment': ('He will pay for the car in six monthly installments.', '他将分六个月付清车款。'),
    'irrationally': ('She did not act irrationally, even under great pressure.', '即使在巨大的压力下，她也没有做出不理智的举动。'),
}
TEMPLATES.update(EXTRA_EXAMPLES)


DETERMINERS = {
    'a', 'an', 'the', 'this', 'that', 'these', 'those', 'my', 'his', 'her', 'our', 'their', 'its',
    'some', 'any', 'many', 'much', 'most', 'all', 'every', 'each', 'no', 'another', 'other',
    'several', 'few', 'both', 'either', 'neither', 'such', 'two', 'three', 'four', 'five', 'six',
    'seven', 'eight', 'nine', 'ten', 'one', 'first', 'second', 'last', 'next',
}
FINITE_WORDS = {
    'is', 'are', 'was', 'were', 'am', 'be', 'been', 'has', 'have', 'had', 'do', 'does', 'did',
    'can', 'could', 'will', 'would', 'shall', 'should', 'may', 'might', 'must', 'isn\'t', 'aren\'t',
    'wasn\'t', 'weren\'t', 'don\'t', 'doesn\'t', 'didn\'t', 'won\'t', 'can\'t', 'couldn\'t', 'shouldn\'t',
    'wouldn\'t', 'hasn\'t', 'haven\'t', 'hadn\'t',
}
NON_FINITE_LABELS = {'现在分词', '过去分词', '过去式/过去分词'}


BASE_FINITE_VERBS = {
    'cost', 'spin', 'remain', 'seem', 'appear', 'belong', 'depend', 'contain', 'include', 'require',
    'lack', 'exist', 'occur', 'matter', 'mean', 'apply', 'consist', 'differ', 'vary', 'suit', 'fit',
    'last', 'hold', 'measure', 'weigh', 'equal', 'total', 'cover', 'stretch', 'extend', 'open',
    'close', 'start', 'end', 'serve', 'help', 'work', 'fail', 'rise', 'fall', 'grow', 'change',
    'increase', 'decrease', 'reduce', 'improve', 'protect', 'provide', 'offer', 'produce', 'carry',
}
BAD_FRAGMENT_STARTS = {
    'in', 'on', 'at', 'from', 'with', 'by', 'for', 'of', 'about', 'through', 'under', 'over',
    'between', 'among', 'during', 'after', 'before', 'without', 'within', 'into', 'onto', 'upon',
    'to', 'than', 'as', 'if', 'when', 'while', 'because', 'although', 'though', 'unless', 'since',
    'until', 'so', 'but', 'and', 'or', 'nor', 'yet', 'not', 'also', 'then', 'there', 'here',
}


def finite_verb_index(tokens, start=0):
    for i, tok in enumerate(tokens[start:], start):
        t = tok.lower().replace('’', "'")
        if t in FINITE_WORDS:
            return i
        if t in FORM_MAP:
            base, label = FORM_MAP[t]
            if label in ('过去式', '第三人称单数', '不规则变化') or label.startswith('过去式'):
                return i
        if t.endswith('ed') and len(t) > 3 and t not in ('need', 'red', 'bed', 'hundred', 'seed', 'speed'):
            return i
    for i, tok in enumerate(tokens[start:], start):
        if i >= 2 and tok.lower() in BASE_FINITE_VERBS:
            return i
    return -1


def has_finite_verb(tokens, start=0):
    return finite_verb_index(tokens, start) >= 0


def clean_fragment(s):
    s = clean_spaces(s)
    s = s.replace('’', "'").replace('‘', "'").replace('“', '"').replace('”', '"')
    s = re.sub(r'\s*\(\s*=\s*[^)]*\)\s*', ' ', s)
    s = re.sub(r'\s*\([^)]*\)\s*', ' ', s)
    s = re.sub(r'^[\s"\-–—,;:]+', '', s).strip()
    s = re.sub(r'[\s,;:.?!]+$', '', s).strip()
    s = clean_spaces(s)
    return s


def is_clause_fragment(frag, toks):
    """Heuristic: does this fragment read as a complete clause rather than a noun phrase?"""
    if len(toks) < 3:
        return False
    low = frag.lower()
    starts_quote = frag[:1] in ("'", '"')
    first = toks[0].lower()
    if starts_quote:
        return finite_verb_index(toks, 0) >= 0
    # A full sentence should not start with a finite verb unless it is an imperative with a subject-like opener.
    if first in FINITE_WORDS or first.endswith('ing'):
        return False
    idx = finite_verb_index(toks, 1)
    if idx < 0:
        return False
    # For article + noun sequences, reject only when the suspected verb is the noun right after the article
    # ("the need for ..."); auxiliaries after a subject ("the aircraft had ...") are genuine clauses.
    if first in ('a', 'an', 'the') and idx < 2:
        return False
    if low.split()[0] in ('a', 'an', 'the', 'this', 'that', 'these', 'those', 'my', 'his', 'her', 'our', 'their'):
        # Guard against NP fragments like "the need for tolerance and racial harmony"
        if idx == 1 and toks[idx].lower() in BAD_FRAGMENT_STARTS:
            return False
    return True


def find_fragment_example(wl, display):
    """Turn a dictionary phrase fragment into a natural, complete example sentence."""
    pool = fragment_pool.get(wl, [])
    if not pool:
        return None
    best = None
    seen = set()
    for frag, cn in pool:
        if frag in seen or not frag or len(frag) > 84:
            continue
        seen.add(frag)
        if CN_RE.search(frag) or any(x in frag for x in ['=', '...', '..', '…', '(', ')', '[', ']', '<', '>', '|', '/', '\\', ';']):
            continue
        toks = TOKEN_RE.findall(frag)
        if len(toks) < 2 or len(toks) > 15:
            continue
        info = sentence_info(frag)
        if info['n_unknown'] > 0 or wl not in info['bases']:
            continue
        cn = re.sub(r'^[…\.\s]+', '', clean_cn(cn)).strip()
        if not cn:
            continue
        first = toks[0].lower()
        letters = sum(ch.isalpha() or ch.isspace() for ch in frag)
        if letters / max(1, len(frag)) < 0.72:
            continue
        clause = is_clause_fragment(frag, toks)
        if not clause and (first in BAD_FRAGMENT_STARTS or first in FINITE_WORDS or first.endswith('ing')):
            continue
        if not clause and len(toks) < 3:
            continue
        score = info['cet_ratio'] * 10 - (info['n_other'] + info['n_proper']) * 5 - abs(len(toks) - 6) * 0.2
        if clause:
            score += 4.0
        elif first in ('a', 'an', 'the'):
            score += 2.0
        if '…' in cn:
            score -= 1.0
        if score > (best[0] if best else -1e9):
            best = (score, frag, cn, toks, info, clause)
    if not best:
        return None
    _, frag, cn, toks, info, clause = best
    low = frag.lower()
    first = toks[0].lower()
    cn_base = cn.rstrip('。！？.!?；;，,')
    if clause:
        if frag[:1] in ("'", '"'):
            text = frag + '.'
        else:
            text = frag[0].upper() + frag[1:] + '.'
        cn_text = cn if cn.endswith(('.', '。', '!', '?', '！', '？')) else cn + '。'
        return text, cn_text, 'fragment', sentence_info(text)
    if low.startswith(('a ', 'an ')):
        if len(toks) > 7:
            text = f'We are talking about {frag} today.'
            return text, f'今天我们讨论的是{cn_base}。', 'fragment', sentence_info(text)
        text = f'This is {frag}.'
        return text, f'这是{cn_base}。', 'fragment', sentence_info(text)
    if first in DETERMINERS and first not in ('the', 'this', 'that', 'these', 'those'):
        text = f'The story is about {frag}.'
        return text, f'这个故事讲的是{cn_base}。', 'fragment', sentence_info(text)
    # the-NP and bare noun/adjective phrases
    text = f'The lesson is about {frag}.'
    return text, f'这节课讲的是{cn_base}。', 'fragment', sentence_info(text)


def find_example(wl, display):
    """Return (text, cn, source_kind, info)."""
    target = wl
    focus_bid = next((b for b in FOCUS_ORDER if target in book_sets[b]), None)
    cands = []
    seen = set()
    # 1) direct book sentences
    for text, cn, is_exam in direct_pool.get(target, []):
        if text in seen:
            continue
        seen.add(text)
        info = sentence_info(text)
        if info['n_unknown'] == 0 and target in info['bases']:
            cands.append((score_sentence(info, target, False, focus_bid) + 1.5, text, cn, 'dict', info))
    # 2) global sentences (bounded to keep the build fast across 18k words)
    for text, cn, is_exam in global_pool.get(target, [])[:140]:
        if text in seen:
            continue
        seen.add(text)
        info = sentence_info(text)
        if info['n_unknown'] > 0:
            continue
        cands.append((score_sentence(info, target, is_exam, focus_bid), text, cn, 'exam' if is_exam else 'dict', info))
    if cands:
        # Prefer dict if exam margin is small
        cands.sort(key=lambda x: x[0], reverse=True)
        best = cands[0]
        # If best is exam but a dict one is within 2.0, prefer dict
        if best[3] == 'exam':
            dicts = [c for c in cands if c[3] == 'dict']
            if dicts and dicts[0][0] >= best[0] - 2.0:
                best = dicts[0]
        return best[1], best[2], best[3], best[4]
    # 3) repair phrase fragments into complete sentences
    frag = find_fragment_example(wl, display)
    if frag:
        return frag
    # 4) manual templates
    if wl in TEMPLATES:
        text, cn = TEMPLATES[wl]
        info = sentence_info(text)
        return text, cn, 'template', info
    # 5) auto-generated spelling frame (last resort; clearly marked as "auto" in metadata)
    idx = int(hashlib.md5(wl.encode('utf-8')).hexdigest(), 16) % len(AUTO_FRAMES)
    en_t, cn_t = AUTO_FRAMES[idx]
    text = en_t.replace('{w}', display)
    cn = cn_t.replace('{w}', display)
    return text, cn, 'auto', sentence_info(text)


# Phrase fragments from the books, used to build complete examples for words
# whose original entries were only phrases (e.g. "a faithful friend").
fragment_pool = collections.defaultdict(list)
for text, cn, origin, code, hw in raw_sentences:
    frag = clean_fragment(text)
    if not frag or not cn:
        continue
    info = sentence_info(frag)
    if info['n_unknown'] > 0:
        continue
    for b in info['bases']:
        fragment_pool[b].append((frag, cn))
for key, pool in list(fragment_pool.items()):
    seen = set()
    uniq = []
    for frag, cn in pool:
        if frag in seen:
            continue
        seen.add(frag)
        uniq.append((frag, cn))
    fragment_pool[key] = uniq

# Assemble words
word_items = []
missing_examples = []
for wl, meta in master.items():
    contents = meta['contents']
    display = meta['display']
    # phonetics
    us = uk = ''
    for code in DEF_PRIORITY:
        c = contents.get(code)
        if not c:
            continue
        if not us and c.get('usphone'):
            us = clean_phon(c.get('usphone'))
        if not uk and c.get('ukphone'):
            uk = clean_phon(c.get('ukphone'))
        if not us and c.get('phone'):
            us = clean_phon(c.get('phone'))
        if us and uk:
            break
    ecd_rec = ecd_ci.get(wl) or meta.get('ecd')
    if not us and ecd_rec:
        us = clean_phon(ecd_rec.get('phonetic'))
    if not uk:
        uk = us
    if us == uk:
        uk = ''
    # defs
    defs = collect_defs(contents, wl)
    if not defs and ecd_rec:
        for ln in parse_ecdict_defs(ecd_rec['translation']):
            if ' ' in ln:
                p, t = ln.split(' ', 1)
                defs.append((p, t))
    if not defs:
        defs = [('释', '（释义待补充）')]
    phrases = collect_phrases(contents)
    related = collect_related(contents, wl)
    ex = find_example(wl, display)
    if ex is None:
        missing_examples.append((wl, display, defs))
        continue
    text, cn, kind, info = ex
    frq = (ecd_rec.get('frq') if ecd_rec else 0) or 0
    bnc = (ecd_rec.get('bnc') if ecd_rec else 0) or 0
    word_items.append({
        'w': display, 'wl': wl, 'phon': us, 'phonUk': uk,
        'defs': defs, 'phrases': phrases, 'related': related,
        'ex': text, 'cn': cn or '', 'exKind': kind,
        'frq': frq, 'bnc': bnc, 'books': word_books[wl],
    })

print(f'Assembled {len(word_items)} words; missing examples: {len(missing_examples)}')
with open(OUT / 'review_examples.json', 'w', encoding='utf-8') as fh:
    json.dump([{'w': it['w'], 'kind': it['exKind'], 'ex': it['ex'], 'cn': it['cn']} for it in word_items], fh, ensure_ascii=False, indent=0)
if missing_examples:
    from_ecd_missing = [w for w, d, _ in missing_examples if master[w]['from_ecd']]
    from_book_missing = [w for w, d, _ in missing_examples if not master[w]['from_ecd']]
    print(f'  missing from ECDICT-only: {len(from_ecd_missing)}; missing from books: {len(from_book_missing)}')
    print('  BOOK MISSING:', from_book_missing)
    print('  ECD MISSING:', from_ecd_missing)
with open(OUT / 'missing_examples.json', 'w', encoding='utf-8') as fh:
    json.dump([{'w': w, 'display': d, 'defs': defs, 'from_ecd': master[w]['from_ecd']} for w, d, defs in missing_examples], fh, ensure_ascii=False, indent=1)

# Sort: non-middle-school words first, then high frequency, then alphabetically
def sort_key(it):
    rec = ecd_ci.get(it['wl'])
    is_zk = bool(rec and 'zk' in rec['tag'])
    f = it['frq'] if it['frq'] > 0 else 10**9
    return (1 if is_zk else 0, f, it['wl'])
word_items.sort(key=sort_key)
print('Top 30 study order:', [x['w'] for x in word_items[:30]])
print('Bottom 20 (rare/alphabetical):', [x['w'] for x in word_items[-20:]])

# ---------------- Build example lookups: GLOSS + FORMS + ALT ----------------
print('Building token lookup tables...')
gloss = {}      # token -> [phonetic, def, cat]
forms = {}      # token -> [base, label]
alts = {}       # token (also exact entry) -> [base, label]
unresolved = []
tokens_all = set()
for it in word_items:
    for tok in TOKEN_RE.findall(it['ex']):
        tokens_all.add(tok.lower().replace('’', "'"))

# manual gloss first
for tok, (definition, cat) in MANUAL_GLOSS.items():
    if tok in tokens_all:
        rec = ecd_ci.get(tok)
        ph = clean_phon(rec.get('phonetic', '')) if rec else ''
        gloss[tok] = [ph, definition, cat]

for tok in sorted(tokens_all):
    if tok in CET_SET:
        # exact CET entry; if also a known form of another CET word, expose alternative
        if tok in FORM_MAP:
            base, label = FORM_MAP[tok]
            if base in CET_SET and base != tok:
                alts[tok] = [base, label]
        continue
    if tok in gloss:
        continue
    r = resolve_token(tok)
    base = r['base']
    if base in CET_SET and base != tok:
        forms[tok] = [base, r['label'] or '词形变化']
        continue
    if base in gloss and base != tok:
        forms[tok] = [base, r['label'] or '词形变化']
        continue
    if base in MANUAL_GLOSS:
        definition, cat = MANUAL_GLOSS[base]
        rec = ecd_ci.get(base)
        gloss[base] = [clean_phon(rec.get('phonetic', '')) if rec else '', definition, cat]
        if base != tok:
            forms[tok] = [base, r['label'] or '词形变化']
        continue
    # ECDICT
    rec = ecd_ci.get(tok) or ecd_ci.get(base)
    if rec:
        defs = parse_ecdict_defs(rec['translation'])
        def_str = '｜'.join(defs[:2]) if defs else '（暂无释义）'
        if len(def_str) > 96:
            def_str = def_str[:96]
        cat = 'basic' if any(x in BASIC_TAGS for x in rec['tag']) else 'other'
        ph = clean_phon(rec.get('phonetic', ''))
        key = rec['lower']
        if key != tok and key in CET_SET:
            forms[tok] = [key, r['label'] or '词形变化']
        elif key != tok and (key in gloss or key in MANUAL_GLOSS):
            forms[tok] = [key, r['label'] or '词形变化']
        else:
            gloss[key] = [ph, def_str, cat]
            if key != tok:
                forms[tok] = [key, r['label'] or '词形变化']
        continue
    if tok in FORM_MAP:
        base, label = FORM_MAP[tok]
        rec = ecd_ci.get(base)
        if rec:
            defs = parse_ecdict_defs(rec['translation'])
            def_str = '｜'.join(defs[:2]) if defs else '（暂无释义）'
            cat = 'basic' if any(x in BASIC_TAGS for x in rec['tag']) else 'other'
            gloss[base] = [clean_phon(rec.get('phonetic', '')), def_str[:96], cat]
            forms[tok] = [base, label]
            continue
    unresolved.append(tok)

print(f'  gloss entries: {len(gloss)}, forms: {len(forms)}, alts: {len(alts)}, unresolved: {len(unresolved)}')
if unresolved:
    print('  UNRESOLVED:', unresolved[:80])

# ---------------- Coverage stats & validation ----------------
def compute_cov(items):
    tot_tokens = tot_cet = tot_basic = tot_other = 0
    ratios = []
    other_words = collections.Counter()
    words_with_other = 0
    for it in items:
        info = sentence_info(it['ex'])
        # recompute with exact union - sentence_info was cached with same CET_SET
        tot_tokens += info['n_total']; tot_cet += info['n_cet']; tot_basic += info['n_basic']; tot_other += info['n_other'] + info['n_proper']
        ratios.append(info['cet_ratio'])
        if info['n_other'] + info['n_proper'] > 0:
            words_with_other += 1
            for tok, r in info['resolved']:
                if r['cat'] == 'other':
                    other_words[r['base']] += 1
    return {
        'tokens': tot_tokens, 'cet_tokens': tot_cet, 'basic_tokens': tot_basic, 'other_tokens': tot_other,
        'token_cet_ratio': round(tot_cet / tot_tokens * 100, 2) if tot_tokens else 0,
        'avg_sentence_cet_ratio': round(sum(ratios) / len(ratios) * 100, 2) if ratios else 0,
        'words_with_other': words_with_other,
        'sentences_zero_other': len(items) - words_with_other,
        'other_top': other_words.most_common(25),
    }

# ---------------- Per-book coverage ----------------
def compute_book_cov(bid, items):
    bset = book_sets[bid]
    tot = in_book = basic = ext = support = 0
    ratios = []
    for it in items:
        if bid not in it['books']:
            continue
        info = sentence_info(it['ex'])
        ratios.append((info['book_counts'].get(bid, 0) / info['n_total']) if info['n_total'] else 0)
        for tok, r in info['resolved']:
            tot += 1
            if r['base'] in bset:
                in_book += 1
            elif r['base'] in CET4_SET or r['cat'] == 'basic':
                support += 1
                if r['cat'] == 'basic':
                    basic += 1
            else:
                ext += 1
    return {
        'tokens': tot, 'book_tokens': in_book, 'basic_tokens': basic, 'ext_tokens': ext,
        'token_book_ratio': round(in_book / tot * 100, 2) if tot else 0,
        'token_known_ratio': round((in_book + support) / tot * 100, 2) if tot else 0,
        'avg_sentence_book_ratio': round(sum(ratios) / len(ratios) * 100, 2) if ratios else 0,
    }

cov = compute_cov(word_items)
book_meta = []
book_index = collections.OrderedDict()
for b in BOOK_DEFS:
    bid = b['id']
    ids = [i for i, it in enumerate(word_items) if bid in it['books']]
    book_index[bid] = ids
    bcov = compute_book_cov(bid, word_items)
    book_meta.append({
        'id': bid, 'name': b['name'], 'short': b['short'], 'full': b['full'], 'en': b['en'], 'desc': b['desc'],
        'count': len(ids), 'coverage': bcov,
    })
    print(f'  book {bid}: {len(ids)} words, own-vocab token share {bcov["token_book_ratio"]}%')
print('Coverage(all):', json.dumps(cov, ensure_ascii=False))
kind_counts = collections.Counter(x['exKind'] for x in word_items)
print('Example kinds:', dict(kind_counts))

# Validate every token resolves to CET / gloss / form
bad = []
for it in word_items:
    for tok in TOKEN_RE.findall(it['ex']):
        t = tok.lower().replace('’', "'")
        if t in CET_SET or t in gloss:
            continue
        if t in forms and (forms[t][0] in CET_SET or forms[t][0] in gloss):
            continue
        bad.append((it['w'], tok))
print(f'Unresolvable tokens in selected examples: {len(bad)}', bad[:20])

# ---------------- Serialize compact output ----------------
# WORDS item: [w, phon, phonUk, defString, ex, cn, phrases, related, frq]
# defString: 'pos text｜pos text' (display split by ｜)
compact_words = []
for it in word_items:
    def_str = '｜'.join(f'{p} {t}' if p and p != '释' else t for p, t in it['defs'])
    compact_words.append([
        it['w'], it['phon'], it['phonUk'], def_str, it['ex'], it['cn'],
        it['phrases'], it['related'], it['frq'],
    ])

gloss_out = {k: [v[0], v[1], v[2]] for k, v in sorted(gloss.items())}
forms_out = {k: v for k, v in sorted(forms.items()) if not (k in gloss or k in CET_SET)}
alts_out = {k: v for k, v in sorted(alts.items())}

data = {
    'meta': {
        'wordCount': len(compact_words),
        'bookCount': len(book_meta),
        'books': book_meta,
        'glossCount': len(gloss_out),
        'formCount': len(forms_out),
        'generatedFrom': ['kajweb/dict exam word books', 'ECDICT (MIT)'],
        'coverage': cov,
        'exampleKinds': dict(kind_counts),
    },
    'words': compact_words,
    'books': book_index,
    'gloss': gloss_out,
    'forms': forms_out,
    'alts': alts_out,
}
out_path = OUT / 'wordflow_data.json'
with open(out_path, 'w', encoding='utf-8') as fh:
    json.dump(data, fh, ensure_ascii=False, separators=(',', ':'))
print(f'Wrote {out_path} ({os.path.getsize(out_path) / 1024:.1f} KB)')

# Also write a readable sample for manual review
with open(OUT / 'sample_words.json', 'w', encoding='utf-8') as fh:
    json.dump(compact_words[:12] + compact_words[1000:1005] + compact_words[-8:], fh, ensure_ascii=False, indent=2)
print('Done.')
