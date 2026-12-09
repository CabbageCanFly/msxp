from tools.build_local_items import drops, item_page


def test_drops_read_names_from_alt_text_or_the_label_after_the_icon():
    page = ('<img src="https://cdn.meowdb.com/icons/4000005.png" alt="Tree Branch" width="32"/>'
            '<img src="https://cdn.meowdb.com/icons/4010001.png" alt="" width="32" class="w-8"/><span class="min-w-0">Iron Ore</span>'
            '<img src="https://cdn.meowdb.com/icons/4000005.png" alt="" width="32"/><span>Tree Branch</span>'
            '<img src="https://cdn.meowdb.com/icons/9999999.png" alt="" width="32"/>')
    assert drops(page) == {4000005: 'Tree Branch', 4010001: 'Iron Ore'}


def test_item_pages_count_only_monster_drops():
    image = ('<meta property="og:image" content="https://og.example/og?title=Animal+Fur+Bundle&amp;subtitle=Etc+%C2%B7+Monster+Drop'
             '&amp;hero=https%3A%2F%2Fexample%2Fapi%2Fassets%2Ficons%2F4000062&amp;sig=x"/>')
    page = image + '<meta name="description" content="Where to get Animal Fur Bundle: dropped by Fire Boar, Stirge and 2 other monsters. Used to craft Cloth."/>'
    assert item_page(page) == [4000062, 'Animal Fur Bundle', ['Fire Boar', 'Stirge']]
    quests = image + '<meta name="description" content="Where to get it: dropped by Mano, 2 other monsters or a reward from 2 quests."/>'
    assert item_page(quests)[2] == ['Mano']
    scroll = ('<meta property="og:image" content="https://og.example/og?title=Axe+Scroll&amp;eyebrow=Item+%C2%B7+Use+%C2%B7+Scroll'
              '&amp;hero=https%3A%2F%2Fexample%2Fapi%2Fassets%2Ficons%2F2043103"/><meta name="description" content="Success rate: 10%."/>')
    assert item_page(scroll) is None


def test_fetch_waits_the_minimum_gap_and_stops_at_a_refusal(monkeypatch):
    import pytest
    from urllib.error import HTTPError
    import tools.build_local_items as b
    waits = []
    monkeypatch.setattr(b.time, 'sleep', waits.append)
    def refuse(request, timeout):
        raise HTTPError(request.full_url, 403, 'Forbidden', {}, None)
    monkeypatch.setattr(b, 'urlopen', refuse)
    with pytest.raises(SystemExit):
        b.fetch('https://example.invalid/item-db/1', 2)
    assert waits == [b.MIN_GAP]


def test_fetch_asks_for_gzip_and_unpacks_it(monkeypatch):
    import gzip
    import tools.build_local_items as b
    monkeypatch.setattr(b.time, 'sleep', lambda s: None)
    class Response:
        headers = {'Content-Encoding': 'gzip'}
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return gzip.compress(b'<html>page</html>')
    asked = []
    monkeypatch.setattr(b, 'urlopen', lambda request, timeout: (asked.append(request.get_header('Accept-encoding')), Response())[1])
    assert b.fetch('https://example.invalid/item-db/1', 0) == b'<html>page</html>'
    assert asked == ['gzip']


def test_msio_items_keep_pickups_in_sheet_order():
    import tools.build_local_items as b
    row = lambda gid, top, sub, cash=False, name='X': {'id': gid, 'name': name, 'isCash': cash, 'typeInfo': {'overallCategory': top, 'subCategory': sub}}
    listing = [row(1302000, 'Equip', 'One-Handed Sword'), row(30000, 'Equip', 'Hair'), row(2000000, 'Use', 'Potion'),
               row(4000019, 'Etc', 'Monster Drop'), row(5000000, 'Cash', 'Pet', cash=True), row(1002186, 'Equip', 'Hat', cash=True),
               row(3010000, 'Setup', 'Chair'), row(4000020, 'Etc', 'Monster Drop', name=' '), row(2000008, 'Use', 'Potion')]  # Same name as 2000000.
    assert [x['id'] for x in b.msio_items(listing)] == [4000019, 2000000, 1302000]  # Etc, Use, Equip; no hair, cash, setup or nameless.


def test_shipped_catalog_has_unique_names_ids_and_valid_icon_slots():
    import json
    from PIL import Image
    from tools.build_local_items import OUT

    data = json.loads((OUT / 'items.json').read_text(encoding='utf-8'))
    rows = data['items']
    assert all(len(r) in (4, 6) and isinstance(r[2], int) and r[2] > 0 for r in rows)
    assert len({r[2] for r in rows}) == len(rows)
    assert len({(r[0].casefold(), r[1]) for r in rows}) == len(rows)
    assert all(r[0].strip() and r[1] in ('Equip', 'Use', 'Etc') for r in rows)
    for sheet in {r[4] for r in rows if len(r) == 6}:
        with Image.open(OUT / f'icons-{sheet}.png') as image:
            assert image.size == (data['cell'] * data['perRow'],) * 2
            for row in rows:
                if len(row) == 6 and row[4] == sheet:
                    assert 0 <= row[5] < data['perRow'] ** 2
