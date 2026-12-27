"""Requests that add files to a table. They can be slow, so they run without the server lock."""
from backend import documents, links

ACTIONS = frozenset({'doc_check', 'doc_upload', 'doc_more', 'doc_link', 'doc_copy'})


def _text(body, key):
    value = body.get(key)
    if not isinstance(value, str):
        raise ValueError('doc_invalid')
    return value


def handle(action, body, data):
    """body['id'] (and 'to' for doc_copy) were already checked to be existing tables."""
    k = body['id']
    if action == 'doc_check':
        return documents.check(data, k, _text(body, 'name'), _text(body, 'sha256'))
    if action == 'doc_upload':
        replace = body.get('replace')
        if replace is not None and not isinstance(replace, str):
            raise ValueError('doc_invalid')
        return documents.upload(data, k, _text(body, 'name'), _text(body, 'data'),
                                replace=replace, force=body.get('force') is True)
    if action == 'doc_more':
        return documents.more(data, k, _text(body, 'doc'))
    if action == 'doc_link':
        if not isinstance(body.get('url'), str):
            raise ValueError('link_invalid')
        return documents.add_link(data, k, links.fetch(body['url']))
    if action == 'doc_copy':
        return documents.copy(data, k, _text(body, 'doc'), _text(body, 'to'))
    raise ValueError('doc_invalid')
