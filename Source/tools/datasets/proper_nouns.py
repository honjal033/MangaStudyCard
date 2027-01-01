"""Dataset-only proper-name exclusion; never edits study cards."""
import json, sys, unicodedata
from pathlib import Path
APP=Path(__file__).resolve().parents[3]
def canonical(s): return ''.join(unicodedata.normalize('NFKC',s).split()).casefold()
class ProperNounFilter:
    def __init__(self):
        path=APP/'Adapters/ja-ko/Datasets/proper_noun_policy.json'
        self.policy=json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
        self.enabled=self.policy.get('enabled',False)
        self.exempt={canonical(w) for w in self.policy.get('exempt_works',[])}
        self.terms={canonical(k):v for k,v in self.policy.get('terms_by_work',{}).items()}
        self.cache={}
        if self.enabled:
            try: from fugashi import Tagger
            except ImportError:
                if not __package__:
                    sys.path.insert(0, str(APP / "Source"))
                from core.worker_runtime import WorkerRuntime
                sys.path.append(str(WorkerRuntime(APP).packages))
                from fugashi import Tagger
            self.tagger=Tagger()
    def matches(self,row):
        if not self.enabled: return []
        works={canonical(s['work_key']) for s in row['sources']}
        if works <= self.exempt: return []
        original=unicodedata.normalize('NFKC',row['original'])
        hits=set()
        for work in works-self.exempt:
            for term in self.terms.get(work,[]):
                if unicodedata.normalize('NFKC',term) in original: hits.add(term)
        if original not in self.cache:
            self.cache[original]=[w.surface for w in self.tagger(original) if w.feature.pos2=='固有名詞']
        hits.update(self.cache[original])
        return sorted(hits)
