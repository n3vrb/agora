"""Search and usage reports computed from Agora's saved messages."""
from collections import Counter
from characters import normalize_text


def search(messages, query, character, limit):
    term = normalize_text(query)
    matches = [
        dict(message, index=index)
        for index, message in reversed(list(enumerate(messages)))
        if (character is None or message['i'] == character) and term in normalize_text(message['t'])
    ]
    return dict(messages=matches[:limit], total=len(matches))


def usage(messages):
    models = Counter(message['model'] for message in messages if message.get('model'))
    providers = Counter()
    for model, count in models.items():
        providers[model.partition(':')[0]] += count
    return dict(total=sum(models.values()),
                by_model=[dict(model=model, count=count) for model, count in models.most_common()],
                by_provider=[dict(provider=provider, count=count) for provider, count in providers.most_common()])
