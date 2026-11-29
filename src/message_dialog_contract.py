"""Data-only contract for shared structured messages (no Qt dependency)."""

def validate_sections(sections):
    if not isinstance(sections, list):
        raise ValueError('sections は配列です')
    result = []
    for section in sections:
        if not isinstance(section, dict):
            raise ValueError('section はオブジェクトです')
        kind = section.get('type')
        if kind not in ('field', 'list', 'details', 'text', 'warning'):
            raise ValueError(f'未対応の section type: {kind}')
        keys = {'type', 'caption', 'items' if kind == 'list' else 'value'}
        if kind == 'field':
            keys.add('emphasis')
        if kind == 'list':
            keys.add('tone')
            if section.get('tone', 'normal') not in ('normal', 'warning'):
                raise ValueError('tone は normal または warning です')
        if set(section) - keys:
            raise ValueError('未知の section 項目があります')
        if kind in ('field', 'list', 'details') and not isinstance(section.get('caption'), str):
            raise ValueError('caption は文字列です')
        if kind in ('text', 'warning') and 'caption' in section:
            raise ValueError('text/warning に caption は指定できません')
        if kind == 'list':
            if not isinstance(section.get('items'), list) or not all(isinstance(v, str) for v in section['items']):
                raise ValueError('items は文字列の配列です')
        elif not isinstance(section.get('value'), str):
            raise ValueError('value は文字列です')
        if 'emphasis' in section and type(section['emphasis']) is not bool:
            raise ValueError('emphasis は真偽値です')
        result.append(dict(section))
    return result
