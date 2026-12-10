"""HTTP security and persistence checks on a disposable D1 emulator only."""
import json
import os
import sys
import uuid
import ssl
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from playwright.sync_api import sync_playwright
from scramp import ScramClient

BASE=os.environ.get('BOOFOOD_TEST_URL','https://localhost:8788')
assert BASE=='https://localhost:8788', 'Never run synthetic mutation tests on production'
fixture=json.loads(Path(sys.argv[1]).read_text())
def op():return str(uuid.uuid4())
with sync_playwright() as p:
    request=p.request.new_context(ignore_https_errors=True)
    assert request.get(BASE+'/api/v1/visits').status==401
    assert request.post(BASE+'/api/v1/auth/login',data={'key':fixture['keys'][0]},headers={'Origin':'https://evil.invalid'}).status==403
    login=request.post(BASE+'/api/v1/auth/login',data={'key':fixture['keys'][0]},headers={'Origin':BASE})
    assert login.status==200
    cookie=login.headers['set-cookie']
    assert cookie.startswith('__Host-boofood=') and all(x in cookie for x in ['Secure','HttpOnly','SameSite=Strict','Path=/'])
    csrf=login.json()['csrf'];headers={'Origin':BASE,'X-CSRF-Token':csrf}
    assert request.post(BASE+'/api/v1/visits',data={},headers={'Origin':BASE}).status==403
    assert request.post(BASE+'/api/v1/visits',data={},headers={**headers,'Origin':'https://evil.invalid'}).status==403
    places=request.get(BASE+'/api/v1/restaurants').json()['restaurants']
    assert fixture['other_place'] not in [r['id'] for r in places]
    other_entry={'op_id':op(),'restaurant_id':fixture['other_place'],'local_date':'2026-12-09','meal_kind':'dinner'}
    assert request.post(BASE+'/api/v1/visits',data=other_entry,headers=headers).status==404
    entry={'op_id':op(),'restaurant_id':fixture['restaurants'][0],'local_date':'2026-12-09','meal_kind':'dinner','total_cents':2100,'diners':2}
    created=request.post(BASE+'/api/v1/visits',data=entry,headers=headers)
    assert created.status==201
    assert request.post(BASE+'/api/v1/visits',data=entry,headers=headers).json()==created.json()
    assert request.post(BASE+'/api/v1/visits',data={**entry,'total_cents':2200},headers=headers).status==409
    race={**entry,'op_id':op()}
    session='; '.join(c['name']+'='+c['value'] for c in request.storage_state()['cookies'])
    def send_same_operation(_):
        req=urllib.request.Request(BASE+'/api/v1/visits',data=json.dumps(race).encode(),method='POST',headers={**headers,'Cookie':session,'Content-Type':'application/json'})
        with urllib.request.urlopen(req,context=ssl._create_unverified_context()) as response:return json.load(response)
    with ThreadPoolExecutor(max_workers=2) as pool:race_results=list(pool.map(send_same_operation,range(2)))
    assert race_results[0]==race_results[1]
    assert sum(v['id']==race['op_id'] for v in request.get(BASE+'/api/v1/visits').json()['visits'])==1
    vid=created.json()['id']
    assert sum(v['id']==vid for v in request.get(BASE+'/api/v1/visits').json()['visits'])==1
    rating={'op_id':op(),'expected_version':0,'stars':5,'user_id':fixture['people'][1]}
    assert request.put(BASE+'/api/v1/visits/'+vid+'/rating',data=rating,headers=headers).status==200
    visit=next(v for v in request.get(BASE+'/api/v1/visits').json()['visits'] if v['id']==vid)
    assert [r['user_id'] for r in visit['ratings']]==[fixture['people'][0]], 'Client cannot impersonate partner'
    second=p.request.new_context(ignore_https_errors=True)
    sl=second.post(BASE+'/api/v1/auth/login',data={'key':fixture['keys'][1]},headers={'Origin':BASE})
    assert sl.status==200
    sh={'Origin':BASE,'X-CSRF-Token':sl.json()['csrf']}
    assert second.put(BASE+'/api/v1/visits/'+vid+'/rating',data={'op_id':rating['op_id'],'expected_version':0,'stars':3},headers=sh).status==200
    merged=next(v for v in request.get(BASE+'/api/v1/visits').json()['visits'] if v['id']==vid)
    assert {r['user_id']:r['stars'] for r in merged['ratings']}=={fixture['people'][0]:5,fixture['people'][1]:3}
    assert request.put(BASE+'/api/v1/visits/'+vid+'/rating',data={**rating,'op_id':op(),'stars':2},headers=headers).status==409
    edit={'op_id':op(),'expected_version':1,'total_cents':None}
    assert request.patch(BASE+'/api/v1/visits/'+vid,data=edit,headers=headers).status==200
    assert request.patch(BASE+'/api/v1/visits/'+vid,data={**edit,'op_id':op()},headers=headers).status==409
    assert request.get(BASE+'/api/v1/restaurants/unknown').status==404
    context={'local_date':'2026-12-14','mode':'auto','exploration':.25}
    monday=request.post(BASE+'/api/v1/recommendations/preview',data=context,headers=headers).json()['distribution']
    friday=request.post(BASE+'/api/v1/recommendations/preview',data={**context,'local_date':'2026-12-18'},headers=headers).json()['distribution']
    assert abs(sum(monday.values())-1)<1e-10
    assert monday!=friday
    for rid in fixture['restaurants'][3:]:assert rid not in monday
    cake=request.post(BASE+'/api/v1/recommendations/preview',data={**context,'mode':'cake'},headers=headers).json()['distribution']
    assert list(cake)==[fixture['restaurants'][3]]
    cheap=request.post(BASE+'/api/v1/recommendations/preview',data={**context,'budget_cents':100},headers=headers).json()['distribution']
    assert cheap=={}
    assert request.post(BASE+'/api/v1/recommendations/preview',data={**context,'exploration':2},headers=headers).status==400
    assert request.post(BASE+'/api/v1/visits',data={'op_id':op(),'meal_kind':'home','local_date':'2026-99-99'},headers=headers).status==400
    assert request.post(BASE+'/api/v1/visits',data={'notes':'x'*70000},headers=headers).status==413
    # Private handoff import is previewed, role-checked and does not fabricate observations.
    catalog=[{'id':'synthetic-import-'+str(i),'name':'Synthetic import '+str(i),'category':'cake' if i==36 else 'fast','state':'excluded' if i==2 else 'active','tried_confirmed':'unknown','price_low_cents':'1000','price_high_cents':'1200','cuisines':'synthetic','notes':'Synthetic source only','user1_target':'0.6','user2_target':''} for i in range(37)]
    visits_before=request.get(BASE+'/api/v1/visits').json()['visits']
    for _ in range(2):
        preview=request.post(BASE+'/api/v1/catalog/import/validate',data={'rows':catalog},headers=headers)
        assert preview.status==200
        result=request.post(BASE+'/api/v1/catalog/import/commit',data={'op_id':op(),'rows':catalog,'expected_revision':preview.json()['revision'],'confirm':True},headers=headers)
        assert result.status==200
    assert sum(r['name'].startswith('Synthetic import ') for r in request.get(BASE+'/api/v1/restaurants').json()['restaurants'])==37
    assert request.get(BASE+'/api/v1/visits').json()['visits']==visits_before
    # Curated facts remain tenant scoped, versioned and independent from observations.
    source_id='synthetic-import-0'
    rid=str(uuid.uuid5(uuid.NAMESPACE_URL,fixture['household']+'/boofood/'+source_id))
    enrichment={'entries':[{'source_id':source_id,'profile':{'official_name':'Synthetic researched place','operating_status':'operating','source_url':'https://example.com','verified_at':'2026-12-09'},'locations':[{'key':'primary-location','label':'Synthetic branch','address':'123 Synthetic Street','intervals':[[660,1260]],'verified_at':'2026-12-09','source_kind':'official'}],'menu_items':[{'key':'bowl','name':'Synthetic researched bowl','category':'Bowls','suitability':'confirm','price_cents':None,'location_key':'primary-location'}]}]}
    preview=request.post(BASE+'/api/v1/catalog/enrichment/validate',data=enrichment,headers=headers)
    assert preview.status==200,preview.text()
    imported=request.post(BASE+'/api/v1/catalog/enrichment/commit',data={**enrichment,'op_id':op(),'confirm':True,'expected_revision':preview.json()['revision']},headers=headers)
    assert imported.status==200,imported.text()
    detail=request.get(BASE+'/api/v1/restaurants/'+rid+'/details')
    assert detail.status==200,detail.text()
    facts=detail.json();assert len(facts['menu_items'])==1 and facts['menu_items'][0]['price_cents'] is None
    assert facts['restaurant']['dietary_status']=='unknown'
    assert all(x['observations']==0 for x in facts['preferences'])
    assert request.get(BASE+'/api/v1/restaurants/'+fixture['other_place']+'/details').status==404
    assert second.post(BASE+'/api/v1/catalog/enrichment/validate',data=enrichment,headers=sh).status==403
    item=facts['menu_items'][0]
    change={'op_id':op(),'expected_version':1,'price_cents':1275}
    assert request.patch(BASE+'/api/v1/menu-items/'+item['id'],data=change,headers=headers).status==200
    assert request.patch(BASE+'/api/v1/menu-items/'+item['id'],data={**change,'op_id':op()},headers=headers).status==409
    assert request.patch(BASE+'/api/v1/menu-items/'+item['id'],data={'op_id':op(),'expected_version':2,'source_url':'javascript:alert(1)'},headers=headers).status==400
    assert request.post(BASE+'/api/v1/restaurants/'+rid+'/menu-items',data={'op_id':op(),'name':'Synthetic foreign branch','location_id':str(uuid.uuid4())},headers=headers).status==400
    loc=facts['locations'][0]
    change_branch={'op_id':op(),'expected_version':loc['version'],'label':'Corrected synthetic branch','address':'456 Synthetic Street','phone':'','website_url':'','map_url':'','menu_url':'','hours_source_url':'https://example.com/hours','source_kind':'official','uncertainty':'Synthetic source','schedule':{'known':True,'checked_at':'2026-12-09','intervals':[[600,1200]]}}
    branch_update=request.put(BASE+'/api/v1/locations/'+loc['id'],data=change_branch,headers=headers)
    assert branch_update.status==200,branch_update.text()
    assert request.put(BASE+'/api/v1/locations/'+loc['id'],data={**change_branch,'op_id':op()},headers=headers).status==409
    facts=request.get(BASE+'/api/v1/restaurants/'+rid+'/details').json()
    assert facts['locations'][0]['address']=='456 Synthetic Street'
    assert [(x['start_minute'],x['end_minute']) for x in facts['intervals']]==[(600,1200)]
    assert request.get(BASE+'/api/v1/visits').json()['visits']==visits_before
    # Full data restore must leave authentication and unrelated households intact.
    exported=request.get(BASE+'/api/v1/export')
    assert exported.status==200
    backup=exported.json()['backup']
    assert not {'login_keys','sessions','login_attempts'} & set(backup['tables'])
    member=p.request.new_context(ignore_https_errors=True)
    ml=member.post(BASE+'/api/v1/auth/login',data={'key':fixture['keys'][1]},headers={'Origin':BASE})
    assert ml.status==200
    assert member.post(BASE+'/api/v1/import/validate',data={'backup':backup},headers={'Origin':BASE,'X-CSRF-Token':ml.json()['csrf']}).status==403
    validation=request.post(BASE+'/api/v1/import/validate',data={'backup':backup},headers=headers)
    assert validation.status==200
    restore={'op_id':op(),'backup':backup,'expected_revision':validation.json()['revision'],'confirm':True}
    assert request.post(BASE+'/api/v1/import/commit',data={**restore,'confirm':False},headers=headers).status==400
    result=request.post(BASE+'/api/v1/import/commit',data=restore,headers=headers)
    assert result.status==200
    assert request.post(BASE+'/api/v1/import/commit',data=restore,headers=headers).json()==result.json()
    assert request.get(BASE+'/api/v1/export').json()['backup']==backup
    other=p.request.new_context(ignore_https_errors=True)
    assert other.post(BASE+'/api/v1/auth/login',data={'key':fixture['other_key']},headers={'Origin':BASE}).status==200
    assert [r['id'] for r in other.get(BASE+'/api/v1/restaurants').json()['restaurants']]==[fixture['other_place']]
    # Standard SCRAM proof succeeds once; replay and tampering are rejected.
    protocol=p.request.new_context(ignore_https_errors=True)
    client=ScramClient(['SCRAM-SHA-256'],fixture['credentials'][0]['username'],fixture['credentials'][0]['password'])
    begun=protocol.post(BASE+'/api/v1/auth/scram/begin',data={'first':client.get_client_first()},headers={'Origin':BASE})
    assert begun.status==200
    client.set_server_first(begun.json()['server_first'])
    proof={'challenge_id':begun.json()['challenge_id'],'final':client.get_client_final()}
    authenticated=protocol.post(BASE+'/api/v1/auth/scram/finish',data=proof,headers={'Origin':BASE})
    assert authenticated.status==200
    client.set_server_final(authenticated.json()['server_final'])
    assert protocol.get(BASE+'/api/v1/me').json()['id']==fixture['people'][0]
    assert protocol.post(BASE+'/api/v1/auth/scram/finish',data=proof,headers={'Origin':BASE}).status==401
    invalid_client=ScramClient(['SCRAM-SHA-256'],fixture['credentials'][0]['username'],'synthetic-wrong-password')
    invalid_start=protocol.post(BASE+'/api/v1/auth/scram/begin',data={'first':invalid_client.get_client_first()},headers={'Origin':BASE})
    assert invalid_start.status==200
    invalid_client.set_server_first(invalid_start.json()['server_first'])
    assert protocol.post(BASE+'/api/v1/auth/scram/finish',data={'challenge_id':invalid_start.json()['challenge_id'],'final':invalid_client.get_client_final()},headers={'Origin':BASE}).status==401
    assert request.post(BASE+'/api/v1/auth/logout',data={},headers=headers).status==200
    assert request.get(BASE+'/api/v1/visits').status==401
    print('Worker HTTP security: tenant isolation, own ratings, CSRF/origin, cookie flags, idempotency, stale edits, hard filters, dessert isolation, validated 37-row import, backup roundtrip, validation and revocation: PASS')
