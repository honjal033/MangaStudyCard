"""Dictionary pronunciation to Korean learning transliteration (not translation)."""
from functools import lru_cache
import json
from importlib.resources import files
from pathlib import Path
import unicodedata
import re

@lru_cache(maxsize=1)
def _get_tagger():
    # Only the reading worker has the morphological dictionary. CLI discovery runs in the reader.
    from fugashi import Tagger
    return Tagger()


_kana = {}
for japanese, korean in (
    ('アイウエオ', '아 이 우 에 오'), ('カキクケコ', '카 키 쿠 케 코'),
    ('ガギグゲゴ', '가 기 구 게 고'), ('サシスセソ', '사 시 스 세 소'),
    ('ザジズゼゾ', '자 지 즈 제 조'), ('タチツテト', '타 치 츠 테 토'),
    ('ダヂヅデド', '다 지 즈 데 도'), ('ナニヌネノ', '나 니 누 네 노'),
    ('ハヒフヘホ', '하 히 후 헤 호'), ('バビブベボ', '바 비 부 베 보'),
    ('パピプペポ', '파 피 푸 페 포'), ('マミムメモ', '마 미 무 메 모'),
    ('ヤユヨ', '야 유 요'), ('ラリルレロ', '라 리 루 레 로'),
    ('ワヰヱヲヴ', '와 이 에 오 부'), ('ァィゥェォ', '아 이 우 에 오')):
    _kana.update(zip(japanese, korean.split()))
for first, syllables in {'キ':'캬 큐 쿄','ギ':'갸 규 교','シ':'샤 슈 쇼',
    'ジ':'자 주 조','チ':'차 추 초','ニ':'냐 뉴 뇨','ヒ':'햐 휴 효',
    'ビ':'뱌 뷰 뵤','ピ':'퍄 퓨 표','ミ':'먀 뮤 묘','リ':'랴 류 료'}.items():
    _kana.update(zip((first+c for c in 'ャュョ'),syllables.split()))
_kana.update({'ティ':'티','ディ':'디','トゥ':'투','ドゥ':'두','ファ':'파','フィ':'피',
              'フェ':'페','フォ':'포','シェ':'셰','ジェ':'제','チェ':'체','ウィ':'위',
              'ウェ':'웨','ウォ':'워','ヴァ':'바','ヴィ':'비','ヴェ':'베','ヴォ':'보',
              'デュ':'듀','テュ':'튜','フュ':'퓨','イェ':'예','クァ':'콰','クィ':'퀴','クェ':'퀘','クォ':'쿼',
              'ャ':'야','ュ':'유','ョ':'요','ヮ':'와','ヵ':'카','ヶ':'케'})


def kana_to_hangul(text):
    text = unicodedata.normalize('NFKC', text)
    text = ''.join(chr(ord(c)+96) if 'ぁ' <= c <= 'ゖ' else c for c in text)
    output = ''
    i = 0
    while i < len(text):
        char = text[i]
        if char in 'ンッ' and output and '가' <= output[-1] <= '힣':
            last = ord(output[-1])-0xAC00
            if last % 28 == 0:
                final = 4 if char == 'ン' else (1 if bool(text[i+1:i+2]) and text[i+1:i+2] in 'カキクケコガギグゲゴ' else 17 if bool(text[i+1:i+2]) and text[i+1:i+2] in 'パピプペポ' else 19)
                output = output[:-1]+chr(0xAC00+last+final)
            else:
                output += '응' if char == 'ン' else '읏'
        elif char == 'ー' and output and '가' <= output[-1] <= '힣':
            vowel = (ord(output[-1])-0xAC00)//28 % 21
            output += '아애아애어에어에오오오외오우우우위우으의이'[vowel]
        elif text[i:i+2] in _kana:
            output += _kana[text[i:i+2]]
            i += 1
        else:
            output += _kana.get(char, {'ン':'응','ッ':'읏','。':'.','、':',','！':'!','？':'?'}.get(char,char))
        i += 1
    return output


@lru_cache(maxsize=1)
def _reading_dictionary():
    return json.loads((files(__package__) / 'reading-dictionary.json').read_text('utf-8-sig'))


def _series_key(value):
    return ''.join(unicodedata.normalize('NFKC', value).split()).casefold()


@lru_cache(maxsize=64)
def _dictionary_matcher(series):
    data = _reading_dictionary()
    entries = dict(data.get('global', {}))
    if series:
        for name, work in data.get('works', {}).items():
            if _series_key(series) in {_series_key(n) for n in [name, *work.get('aliases', [])]}:
                entries.update(work['entries'])
                break
    entries = {unicodedata.normalize('NFKC', key): value for key, value in entries.items()}
    alternatives = [('(?<![0-9])' if key[0].isdigit() else '') + re.escape(key)
                    for key in sorted(entries, key=len, reverse=True) if key]
    return entries, re.compile('|'.join(alternatives)) if alternatives else None


def _pronunciations(text, series):
    tagger = _get_tagger()
    entries, matcher = _dictionary_matcher(series)
    end = 0
    for match in matcher.finditer(text) if matcher else ():
        for word in tagger(text[end:match.start()]):
            yield word.feature.pron or word.surface
        yield entries[match.group()]
        end = match.end()
    for word in tagger(text[end:]):
        yield word.feature.pron or word.surface


def latin_dialogue(text):
    """An English line can occur on a page whose source language is Japanese."""
    letters = [c for c in unicodedata.normalize('NFKC', text) if c.isalpha()]
    return bool(letters) and all('LATIN' in unicodedata.name(c, '') for c in letters)


def reading_with_issues(text, series=''):
    if latin_dialogue(text):
        return '', []
    parts, issues = [], []
    for pronunciation in _pronunciations(unicodedata.normalize('NFKC', text), series):
        # Standalone prolongation marks can be separate dictionary tokens.
        if pronunciation.startswith('ー') and parts and '가' <= parts[-1][-1:] <= '힣':
            parts[-1] = kana_to_hangul(parts[-1] + pronunciation)
            continue
        value = kana_to_hangul(pronunciation)
        # Punctuation is not an unreadable Japanese word. Keep it as written.
        def unresolved(match):
            raw = match.group(0)
            issues.append(raw)
            return '[읽기 미확인: ' + raw + ']'
        value = re.sub(r'[ぁ-ゖァ-ヺ㐀-鿿\U00020000-\U000323AF]+', unresolved, value)
        if parts and value and all(unicodedata.category(c).startswith('P') or c == 'ー' for c in value):
            parts[-1] += value
        else:
            parts.append(value)
    return ' '.join(parts), list(dict.fromkeys(issues))


def reading(text, series=''):
    return reading_with_issues(text, series=series)[0]
