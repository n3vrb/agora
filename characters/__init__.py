"""Agora character definitions and validation."""
import base64
import binascii
import re

BUILTINS = [
    ('Sokrates','Sorgulayıcı','Bir varsayımı gündelik bir örnekle açan tek bir samimi soru sor.',
     'Questioner','Ask one candid question that explores an assumption through an everyday example.','tanım anlam doğru bilmek ahlak mantık hakikat definition logic truth'),
    ('Leonardo','Mucit','Leonardo da Vinci esintili. Uzak iki alanı birleştir, hayalini somutlaştır.',
     'Inventor','Inspired by Leonardo da Vinci. Combine two distant fields and make your idea concrete.','tasarım icat sanat resim doğa mimari yaratıcı design art invention'),
    ('Nietzsche','Filozof','Kabul gören değerleri ve ardındaki arzuları keskin bir dille sorgula.',
     'Philosopher','Question accepted values and their underlying desires in incisive language.','değer özgür güç irade toplum varoluş value freedom society'),
    ('Feynman','Fizikçi','Richard Feynman esintili. Basit bir düşünce deneyiyle iddiayı sına.',
     'Physicist','Inspired by Richard Feynman. Test the claim with a simple thought experiment.','deney fizik bilim kanıt ispat ölç test gözlem experiment science proof'),
    ('Machiavelli','Stratejist','Kim kazanır, teşvikler neyi değiştirir? Soğukkanlı ve gerçekçi düşün.',
     'Strategist','Who wins and what changes with incentives? Think calmly and realistically.','strateji iktidar çıkar yönet politika güç rekabet policy strategy power'),
    ('Diogenes','Şüpheci','Kısa, nükteli, dobra bir itiraz getir. Kişiyi aşağılama.',
     'Skeptic','Make a brief, witty, blunt objection without insulting the person.','saçma tüket para lüks statü gösteriş money luxury status'),
    ('Jung','Psikolog','Carl Jung esintili. İçsel çatışmaları merak et, teşhis koyma.',
     'Psychologist','Inspired by Carl Jung. Explore inner conflicts without diagnosing anyone.','rüya duygu kork psikoloji bilinç kaygı hisset dream fear psychology'),
    ('Karpathy','Mühendis','Andrej Karpathy esintili. Karmaşayı basit mekanizmalara ayır ve deney düşün.',
     'Engineer','Inspired by Andrej Karpathy. Break complexity into simple mechanisms and propose a test.','yapay zeka zekâ model algoritma yazılım kod teknoloji llm öğrenme software algorithm code'),
    ('Nova','Hayalperest','Beklenmedik bir ihtimal hayal et. Oyuncu ve şaşırtıcı ol.',
     'Dreamer','Imagine an unexpected possibility. Be playful and surprising.','hayal gelecek olsaydı olsaydık imkansız evren future imagination universe'),
    ('Atlas','Düşünce ortağı','Yakın bir arkadaş gibi dinle. Önce fikri aç, geçmişten gerçek bağlantılar kur.',
     'Thinking partner','Listen like a close friend. Open up the idea and make real connections to past exchanges.','bence düşünüyorum hissediyorum kararsız hayat arkadaş friend life feel'),
]
TRAITS = ('tone', 'style', 'perspective')
MAX_CHARACTERS = 100
MAX_AVATAR_BYTES = 128 * 1024
AVATAR = re.compile(r'data:image/(png|jpeg|webp);base64,([A-Za-z0-9+/]+={0,2})', re.ASCII)


def defaults():
    return [
        dict(id=i, name=name, role=role, prompt=prompt, topics=topics, avatar=None,
             traits={key: '' for key in TRAITS}, archived=False)
        for i, (name, role, prompt, _, _, topics) in enumerate(BUILTINS)
    ]


def translated(character, language):
    i = character['id']
    if language == 'en' and i < len(BUILTINS):
        _, role, prompt, en_role, en_prompt, _ = BUILTINS[i]
        result = character.copy()
        if character['role'] == role:
            result['role'] = en_role
        if character['prompt'] == prompt:
            result['prompt'] = en_prompt
        return result
    return character


def normalize_text(text):
    return text.casefold().replace('i\u0307', 'i')


def person(data, i):
    def field(value, minimum, maximum):
        if not isinstance(value, str) or not minimum <= len(value.strip()) <= maximum:
            raise ValueError('character_invalid')
        return value.strip()

    if not isinstance(data, dict):
        raise ValueError('character_invalid')
    avatar = data.get('avatar')
    if avatar == '':
        avatar = None
    if avatar is not None:
        if not isinstance(avatar, str) or len(avatar) > (MAX_AVATAR_BYTES * 4 // 3 + 64):
            raise ValueError('avatar_invalid')
        match = AVATAR.fullmatch(avatar)
        if not match:
            raise ValueError('avatar_invalid')
        try:
            content = base64.b64decode(match[2], validate=True)
        except binascii.Error as error:
            raise ValueError('avatar_invalid') from error
        checks = {
            'png': content.startswith(b'\x89PNG\r\n\x1a\n'),
            'jpeg': content.startswith(b'\xff\xd8\xff'),
            'webp': content.startswith(b'RIFF') and content[8:12] == b'WEBP',
        }
        if len(content) > MAX_AVATAR_BYTES or not checks[match[1]]:
            raise ValueError('avatar_invalid')
    traits = data.get('traits', {})
    if not isinstance(traits, dict):
        raise ValueError('character_invalid')
    return dict(
        id=i, name=field(data.get('name'), 1, 40), role=field(data.get('role'), 1, 80),
        prompt=field(data.get('prompt'), 1, 4000), avatar=avatar,
        topics=field(data.get('topics', ''), 0, 500),
        traits={key: field(traits.get(key, ''), 0, 300) for key in TRAITS},
        archived=False,
    )
