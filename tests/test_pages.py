import random

from overlay_proof import check, pages

ALTO = '''<?xml version="1.0" encoding="UTF-8"?>
<alto xmlns="http://www.loc.gov/standards/alto/ns-v4#"><Layout><Page><PrintSpace>
<TextBlock ID="b1">
 <TextLine ID="l1" HPOS="100" VPOS="200" WIDTH="300" HEIGHT="40" BASELINE="100,235 400,235">
  <String CONTENT="ab" HPOS="100" VPOS="200" WIDTH="40" HEIGHT="40">
   <Glyph CONTENT="a" HPOS="100" VPOS="200" WIDTH="20" HEIGHT="40"/>
   <Glyph CONTENT="b" HPOS="120" VPOS="200" WIDTH="20" HEIGHT="40"/>
  </String>
  <SP/>
  <String CONTENT="cde" HPOS="160" VPOS="200" WIDTH="60" HEIGHT="40"/>
 </TextLine>
</TextBlock></PrintSpace></Page></Layout></alto>'''

PAGE = '''<?xml version="1.0" encoding="UTF-8"?>
<PcGts xmlns="http://schema.primaresearch.org/PAGE/gts/pagecontent/2019-07-15"><Page imageFilename="x.png">
<TextRegion id="r1"><TextLine id="t1"><Coords points="100,200 400,200 400,240 100,240"/>
 <Baseline points="100,235 400,235"/>
 <Word id="w1"><Coords points="100,200 140,200 140,240 100,240"/><TextEquiv><Unicode>ab</Unicode></TextEquiv></Word>
 <Word id="w2"><Coords points="160,200 220,200 220,240 160,240"/><TextEquiv><Unicode>cde</Unicode></TextEquiv></Word>
 <TextEquiv><Unicode>ab cde</Unicode></TextEquiv></TextLine></TextRegion></Page></PcGts>'''


def test_alto(tmp_path):
    p = tmp_path / 'p.xml'
    p.write_text(ALTO)
    (l,) = pages.read_lines(p)
    assert l['read'] == 'ab cde' and l['block'] == 'b1'
    assert len(l['x']) == len(l['read'])
    assert l['x'][0] == [100, 120] and l['x'][1] == [120, 140]       # from the glyphs
    assert l['x'][3] == [160, 180]                                   # spread over the word
    assert l['box'] == [100, 200, 400, 240]


def test_page_xml(tmp_path):
    p = tmp_path / 'p.xml'
    p.write_text(PAGE)
    (l,) = pages.read_lines(p)
    assert l['read'] == 'ab cde' and l['block'] == 'r1'
    assert len(l['x']) == len(l['read'])
    assert l['x'][0] == [100, 120]


def test_plant_changes_one_place():
    rng = random.Random(3)
    text = 'in principio erat verbum, et 1870.'
    for kind in check.KINDS:
        got = check.plant(text, kind, rng)
        assert got, kind
        new, _, what, span = got
        assert new != text, kind
        assert new[:span[0]] == text[:span[0]], f'{kind}: the change starts before its span'
        assert check.sorts_in(new, span), f'{kind}: {what} changed nothing the check can see'


def test_planted_place_is_where_it_was_planted():
    # repeated letters: a diff would put the hole anywhere; the span must be the real one
    for seed in range(20):
        new, i, _, span = check.plant('aaaaaaaaaa', 'drop', random.Random(seed))
        assert check.sorts_in(new, span) == [k for k in (i - 1, i) if 0 <= k < 9]


def test_plant_refuses_what_is_not_there():
    rng = random.Random(0)
    assert check.plant('abc def', 'digit', rng) is None
    assert check.plant('abc def', 'stop', rng) is None
