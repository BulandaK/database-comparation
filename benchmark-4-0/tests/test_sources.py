from app import sources

def test_normalization_and_round_robin():
    a = [sources.row('Pokemon','A','a','https://example.test/a','Set 1','One','1','Rare',{'HP':90})]
    b = [sources.row('My Little Pony','B','b','https://example.test/b','Moon','Twilight','2','R')]
    c = [sources.row('Pokemon','A','duplicate','https://example.test/d','Set 1','Wrong','1','Rare')]
    res=sources.unique_interleave(a+b+c)
    assert len(res)==2
    assert res[0]['category']=='Pokemon'
    assert res[1]['category']=='My Little Pony'
    assert res[0]['properties']['HP']=='90'

def test_pokemon_api_parsing(monkeypatch):
    monkeypatch.setattr(sources,'POKEMON_SETS',['swsh10.5'])
    def fake(url, timeout=45):
        if '/cards/' in url:
            return {'rarity':'Radiant Rare','hp':90,'types':['Colorless'],'attacks':[{'name':'Boost Dash'}]}
        return {'name':'Pokemon GO','cards':[{'id':'swsh10.5-027','localId':'027','name':'Pikachu'}]}
    monkeypatch.setattr(sources,'http_json',fake)
    result=sources.pokemon(1)
    assert len(result)==1
    assert result[0]['card_name']=='Pikachu'
    assert result[0]['rarity']=='Radiant Rare'
    assert result[0]['properties']['HP']=='90'

def test_yugioh_api_parsing(monkeypatch):
    def fake(url,timeout=45):
        return {'data':[{'id':123,'name':'Dark Magician','atk':2500,'type':'Normal Monster',
                         'card_sets':[{'set_name':'Legend of Blue Eyes','set_code':'LOB-005','set_rarity':'Ultra Rare'}]}]}
    monkeypatch.setattr(sources,'http_json',fake)
    result=sources.yugioh(1)
    assert len(result)==1
    assert result[0]['card_number']=='LOB-005'
    assert result[0]['properties']['atk']=='2500'
