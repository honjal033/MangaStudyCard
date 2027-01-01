"""Export final saved translations; never modify application cards or train a model."""
import collections
import datetime
import hashlib
import json
import re
from pathlib import Path
import sqlite3
import unicodedata
if __package__:
    from .proper_nouns import ProperNounFilter
else:
    from proper_nouns import ProperNounFilter

APP = Path(__file__).resolve().parents[3]
OUT = APP / 'Adapters' / 'ja-ko' / 'Datasets'
DB = APP.parents[1] / 'Data' / APP.name / 'library' / 'reader.sqlite'


def digest(value):
    return hashlib.sha256(value.encode('utf-8')).hexdigest()


def normalized(value):
    return ' '.join(unicodedata.normalize('NFC', value).split())


def write_jsonl(path, rows):
    temporary = path.with_suffix(path.suffix + '.tmp')
    with temporary.open('w', encoding='utf-8', newline='\n') as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False) + '\n')
    temporary.replace(path)


def ja_ko_text(card,meta):
    # Active mirrors take precedence; inactive ja-ko stays available for datasets.
    if (meta.get('source_language','ja'),meta.get('target_language','ko'))==('ja','ko'):
        return card.get('original',''),card.get('translation','')
    entry=card.get('language_data',{}).get('ja',{})
    original=card.get('original','') if meta.get('source_language')=='ja' else entry.get('original','')
    return original,entry.get('translations',{}).get('ko',{}).get('translation','')


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    policy_file = OUT / 'review_policy.json'
    policy = json.loads(policy_file.read_text(encoding='utf-8')) if policy_file.exists() else {}
    approved = set(policy.get('approved_pair_ids', []))
    excluded = policy.get('excluded_pairs', {})
    connection = sqlite3.connect(DB.as_uri() + '?mode=ro', uri=True)
    connection.execute('BEGIN')
    metadata = {}
    has_links=connection.execute("select 1 from sqlite_master where type='table' and name='study_card_links'").fetchone()
    links=dict(connection.execute('select book,path from study_card_links')) if has_links else {}
    for bid,source in connection.execute('select id,source from books'):
        source=Path(source)
        default=source.with_name(source.name+'.mscd') if source.is_dir() or source.suffix.lower() not in {'.zip','.cbz','.epub','.png','.jpg','.jpeg','.webp'} else source.with_suffix('.mscd')
        path=Path(links.get(bid,str(default)))
        if not path.is_file() and bid not in links:
            legacy=list((APP/'study_card').glob('*[-_]'+bid[:12]+'.mscd'))
            if len(legacy)==1:path=legacy[0]
        if path.is_file():metadata[bid]=json.loads(path.read_text(encoding='utf-8-sig'))
    names = {b: (s, v) for b, s, v in connection.execute('select book,series,volume from book_names')}
    pages = connection.execute('select c.book,c.page,c.body,b.source from cards c join books b on b.id=c.book order by c.book,c.page').fetchall()
    if connection.execute("select 1 from sqlite_master where type='table' and name='card_languages'").fetchone():
        for bid,src,dst in connection.execute('select book,source,target from card_languages'):
            metadata.setdefault(bid,{}).update(source_language=src,target_language=dst)
    connection.close()
    counts = collections.Counter()
    pairs = {}
    for book, page, body, source in pages:
        meta = metadata.get(book, {})
        series, volume = names.get(book, (meta.get('series') or Path(source).parent.name, meta.get('volume', '')))
        work = normalized(series).casefold() or book
        for card in json.loads(body):
            counts['cards_seen'] += 1
            original,translation=ja_ko_text(card,meta)
            if not isinstance(original, str) or not isinstance(translation, str):
                counts['invalid_text'] += 1
                continue
            a, b = normalized(original), normalized(translation)
            if not a or not b:
                counts['empty_field'] += 1
                continue
            if not any(c.isalnum() for c in a) or not any(c.isalnum() for c in b):
                counts['punctuation_only'] += 1
                continue
            if a == b:
                counts['identical_source_target'] += 1
                continue
            key = digest(a + '\0' + b)
            location = {'book_id': book, 'series': series, 'volume': volume, 'page': page + 1, 'card_id': card.get('id'), 'work_key': work}
            if key in pairs:
                pairs[key]['sources'].append(location)
                counts['duplicate_pairs'] += 1
            else:
                pairs[key] = {'id': key, 'source_language': 'ja', 'target_language': 'ko', 'original': original, 'translation': translation, 'quality_status': 'unreviewed_existing_translation', 'sources': [location]}
    rows = sorted(pairs.values(), key=lambda r: r['id'])
    targets = collections.defaultdict(set)
    reviewed_targets = collections.defaultdict(set)
    for row in rows:
        targets[normalized(row['original'])].add(normalized(row['translation']))
        if row['id'] in approved and row['id'] not in excluded:
            reviewed_targets[normalized(row['original'])].add(normalized(row['translation']))
    works = sorted({s['work_key'] for r in rows for s in r['sources']}, key=digest)
    # Hold out whole works; cross-work duplicate sources are excluded from SFT.
    n = len(works)
    held = max(1, round(n * .1)) if n >= 3 else 0
    split_of = {w: ('test' if i < held else 'validation' if i < held * 2 else 'train') for i, w in enumerate(works)}
    splits = {'train': [], 'validation': [], 'test': []}
    manifest = []
    name_filter = ProperNounFilter()
    for row in rows:
        groups = {split_of[s['work_key']] for s in row['sources']}
        row['quality_status'] = 'text_reviewed' if row['id'] in approved else 'unreviewed_existing_translation'
        if row['id'] in excluded:
            reason = 'review_excluded:' + excluded[row['id']]
        elif row['id'] not in approved:
            reason = 'not_reviewed'
        elif policy.get('quarantine_japanese_residue') and re.search('[ぁ-ゖァ-ヺ]', row['translation']):
            reason = 'unresolved_japanese_in_translation'
        elif len(targets[normalized(row['original'])]) > 1 and not (row['id'] in approved and len(reviewed_targets[normalized(row['original'])]) == 1):
            reason = 'multiple_translations_for_same_source'
        elif len(groups) != 1:
            reason = 'shared_across_splits'
        else:
            reason = None
        if reason is None:
            name_hits = name_filter.matches(row)
            if name_hits:
                reason = 'proper_noun_excluded'
                row['proper_noun_matches'] = name_hits
        row['training_exclusion'] = reason
        if reason:
            counts[reason] += 1
            continue
        split = next(iter(groups))
        splits[split].append({'messages': [
            {'role': 'system', 'content': '일본어 원문을 한국어로 번역하세요. 의미와 존댓말을 유지하고 누락 없이 번역문만 출력하세요.'},
            {'role': 'user', 'content': row['original']},
            {'role': 'assistant', 'content': row['translation']},
        ]})
        manifest.append({'split': split, 'line': len(splits[split]), 'pair_id': row['id']})
    write_jsonl(OUT / 'pairs.jsonl', rows)
    write_jsonl(OUT / 'manifest.jsonl', manifest)
    for split, items in splits.items():
        write_jsonl(OUT / (split + '.jsonl'), items)
    report = {'created_at': datetime.datetime.now(datetime.timezone.utc).isoformat(), 'source': str(DB), 'quality_status': 'reviewed_only_exports', 'text_reviewed_pairs': sum(r['quality_status'] == 'text_reviewed' for r in rows), 'unique_pairs': len(rows), 'works': n, 'counts': dict(counts), 'splits': {k: len(v) for k, v in splits.items()}, 'work_splits': split_of, 'note': '현재 본문 번역을 추출한 데이터. 승인된 검수 완료 쌍만 학습·검증·평가 파일에 포함. 미검수 및 이미지·문맥 확인 필요 항목은 제외. pairs.jsonl은 검수 대기 목록까지 포함하는 원자료이며 학습 입력으로 사용하지 않음.'}
    (OUT / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    # Validate persisted data and source leakage across partitions.
    seen = set()
    for split in splits:
        saved = [json.loads(line) for line in (OUT / (split + '.jsonl')).read_text(encoding='utf-8').splitlines()]
        originals = {normalized(r['messages'][1]['content']) for r in saved}
        assert not seen.intersection(originals), 'Source leakage across splits'
        seen.update(originals)
        assert len(saved) == len(splits[split])
    print(json.dumps({k: v for k, v in report.items() if k != 'work_splits'}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
