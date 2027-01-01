"""Ordered .mscd formats. Each step upgrades the previous format in memory."""
from copy import deepcopy


# Append (version, convert) in release order. Use strings for dotted versions
# so that "1.10" and "1.1" remain distinct in JSON.
FORMATS = ((1, None),)


def current():
    return FORMATS[-1][0]


class ConfirmationRequired(Exception):
    def __init__(self, details):
        self.details = details


def pending(document):
    version = document.get('schema_version') if isinstance(document, dict) else None
    if type(version) not in (int, float, str):
        raise ValueError('자막 파일의 형식 버전이 없거나 올바르지 않습니다.')
    for index, (known, _) in enumerate(FORMATS):
        if version == known or str(version) == str(known):
            break
    else:
        raise ValueError('지원하지 않는 자막 형식 버전입니다. 앱 버전을 확인해 주세요.')
    return FORMATS[index+1:]


def upgrade(document):
    """Return the same object for current files or a converted copy for old ones."""
    steps = pending(document)
    if not steps:
        return document
    result = deepcopy(document)
    for target, convert in steps:
        convert(result)
        result['schema_version'] = target
    return result
