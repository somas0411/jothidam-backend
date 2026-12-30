"""Tests for kp_rules.py: the KP cuspal sub lord rule book and its report output."""

import io
import re
from datetime import datetime

import openpyxl
import pytest

import astro_engine as A
import excel_generator as X
import i18n
import kp_rules as KR
import pdf_generator as PG

NOW = datetime(2026, 11, 5, 11, 40)
ADULT = dict(name='Chart S', dob='1984-11-04', tob='00:20', pob='Chennai', lat=13.0827, lon=80.2707)
MINOR = dict(name='Child', dob='2016-06-01', tob='09:15', pob='Chennai', lat=13.0827, lon=80.2707)
BANNED = re.compile(r'death|longevity|lifespan|maraka|surgery|hospital|accident|disease|illness|'
                    r'divorce|prison|channel|youtube|murali|masterclass', re.I)


@pytest.fixture(scope='module')
def adult():
    return A.compute(now=NOW, **ADULT)


def test_every_rule_has_all_languages():
    langs = [l for l in i18n.LANGS if l != 'bi']
    for r in KR.BOOK['rules']:
        assert set(langs) <= set(r['name']), r['id']
        assert not set(r['favourable']) & set(r['negating']), r['id']
        assert 1 <= r['cusp'] <= 12
    for k, v in KR.BOOK['labels'].items():
        assert set(langs) <= set(v), k


def test_no_banned_words_in_rule_book():
    for r in KR.BOOK['rules']:
        assert not BANNED.search(r['name']['en']), r['id']
    for v in KR.BOOK['labels'].values():
        assert not BANNED.search(v['en'])


def test_adult_rows_and_known_cusp(adult):
    rows = KR.evaluate(adult, NOW)
    assert len(rows) == len(KR.BOOK['rules'])
    assert {r['verdict'] for r in rows} <= {'strong', 'promised', 'mixed', 'weak'}
    tenth = next(r for r in rows if r['id'] == 'KP-10')
    assert tenth['csl'] == adult['kp']['cusps'][9]['sub_lord']
    for r in rows:
        if r['verdict'] == 'weak':
            assert r['window'] is None


def test_birth_time_check(adult):
    """A rule is steady only when its verdict is the same with the clock 1 and 2 minutes off."""
    import kp_timing
    rows = {r['id']: r for r in KR.evaluate(adult, NOW)}
    assert {r['steady'] for r in rows.values()} <= {True, False}
    shifted = [A.kp_shifted(adult, n) for n in KR.TIME_CHECK_MINUTES]
    for rule in KR.BOOK['rules']:
        same = all(KR._judge(rule, k, kp_timing._signified(k))[4] == rows[rule['id']]['verdict'] for k in shifted)
        assert rows[rule['id']]['steady'] == same
    for row, r in zip(KR.table_rows(adult, 'en', NOW), rows.values()):
        assert row[4].endswith(' *') != r['steady']


def test_rules_stay_in_cusp_order():
    cusps = [r['cusp'] for r in KR.BOOK['rules']]
    assert cusps == sorted(cusps) and len({r['id'] for r in KR.BOOK['rules']}) == len(cusps)


def test_deterministic(adult):
    assert KR.evaluate(adult, NOW) == KR.evaluate(A.compute(now=NOW, **ADULT), NOW)


def test_minor_sees_only_education():
    rows = KR.evaluate(A.compute(now=NOW, **MINOR), NOW)
    assert rows and {r['topic'] for r in rows} == {'education'}


@pytest.mark.parametrize('lang', i18n.LANGS)
def test_table_rows_every_language(adult, lang):
    rows = KR.table_rows(adult, lang, NOW)
    assert rows and all(len(r) == 7 for r in rows)
    assert KR.label('section', lang)


def test_excel_full_has_section_basic_does_not(adult):
    def kp_text(product):
        wb = openpyxl.load_workbook(io.BytesIO(X.generate_excel(adult, lang='en', product=product)))
        ws = wb[X._sheet_name('kp', 'en')]
        return ' '.join(str(c.value) for row in ws.iter_rows() for c in row if c.value is not None)
    full = kp_text('full')
    assert KR.label('section', 'en') in full and 'Salaried job' in full
    assert not BANNED.search(full.replace('Kalyani', ''))
    assert KR.label('section', 'en') not in kp_text('basic')


@pytest.mark.parametrize('lang', ['en', 'ta', 'bi'])
def test_pdf_builds(adult, lang):
    full = PG.generate_pdf(adult, lang=lang, product='full')
    basic = PG.generate_pdf(adult, lang=lang, product='basic')
    assert full[:4] == b'%PDF' and len(full) > len(basic)


def _fake_kp(cusp, csl, star, star_occupies, csl_sign, star_sign):
    """A KP block with just what _judge reads: the CSL, its star lord, and their signs and houses."""
    planets = [{'name': csl, 'star_lord': star, 'sign': csl_sign, 'occupies': 3},
               {'name': star, 'star_lord': csl, 'sign': star_sign, 'occupies': star_occupies}]
    return {'cusps': [{'sub_lord': csl if h == cusp else 'Rahu'} for h in range(1, 13)], 'planets': planets}


def _verdict(rule_id, primary, own=(), occupies=None, signs=(1, 1)):
    rule = next(r for r in KR.BOOK['rules'] if r['id'] == rule_id)
    kp = _fake_kp(rule['cusp'], 'Mercury', 'Sun', occupies or primary[0], *signs)
    return KR._judge(rule, kp, {'Mercury': {'primary': list(primary), 'own': list(own)}})[4]


# (rule, houses given by the star lord, expected): worked examples checked by hand
@pytest.mark.parametrize('rule_id, primary, good', [
    ('KP-04C', (9, 2, 4), True),          # vehicle
    ('KP-12', (5, 1, 2), False),          # abroad: no 3, 9 or 12
    ('KP-07B', (7, 1, 2, 4), True),       # business
    ('KP-02', (12, 5, 8), False),         # wealth
    ('KP-09C', (9, 6), True),             # visa
    ('KP-06D', (8, 5), False),            # promotion
    ('KP-04A', (4, 2, 11), True),         # school exams
    ('KP-09B', (6, 2, 11), True),         # admission
    ('KP-10', (10, 6, 11), True),         # career
])
def test_worked_examples(rule_id, primary, good):
    assert _verdict(rule_id, primary) == ('strong' if good and rule_id != 'KP-07B' else 'promised' if good else 'weak')


def test_required_house():
    assert _verdict('KP-04C', (2, 4, 11)) == 'mixed' and _verdict('KP-04C', (2, 9)) == 'strong'
    assert _verdict('KP-06D', (2, 6, 11)) == 'mixed' and _verdict('KP-06D', (6, 10)) == 'strong'
    assert _verdict('KP-06D', (5, 8)) == 'weak'


def test_barren_signs_need_both_planets_and_a_difficulty_house():
    LEO, VIRGO, SCORPIO = 4, 5, 7
    assert _verdict('KP-07A', (12, 2), signs=(VIRGO, LEO)) == 'weak'
    assert _verdict('KP-07A', (12, 2), signs=(VIRGO, SCORPIO)) == 'strong'   # one planet only: no effect
    assert _verdict('KP-07A', (7, 2), signs=(VIRGO, LEO)) == 'strong'        # no difficulty house
    assert [r['id'] for r in KR.BOOK['rules'] if r.get('barren_difficulty')] == ['KP-07A']


@pytest.mark.parametrize('rule_id, event', [('KP-04A', 'education'), ('KP-04B', 'property'), ('KP-04C', 'vehicle'),
                                            ('KP-05A', 'children'), ('KP-07A', 'marriage'), ('KP-07B', 'business'),
                                            ('KP-12', 'abroad')])
def test_rule_book_and_timing_use_the_same_houses(rule_id, event):
    """The KP table and the event timing of one report must not contradict each other."""
    import kp_timing as T
    rule = next(r for r in KR.BOOK['rules'] if r['id'] == rule_id)
    _, cusp, fav, neg, _ = next(e for e in T.EVENTS if e[0] == event)
    assert (rule['cusp'], rule['favourable'], rule['negating']) == (cusp, list(fav), list(neg))
    assert rule.get('required') == T.REQUIRED.get(event)
    assert tuple(rule.get('barren_difficulty', ())) == T.BARREN_DIFFICULTY.get(event, ())
