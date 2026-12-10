"""Real HTTP and Chromium acceptance tests using disposable CI accounts."""
import json
import os
import sys
import uuid
from pathlib import Path
from playwright.sync_api import sync_playwright
from scramp import ScramClient

BASE=os.environ.get('BOOFOOD_TEST_URL','http://127.0.0.1:8787')
fixture=json.loads(Path(sys.argv[1]).read_text())
with sync_playwright() as p:
    # Only the disposable local Worker uses a self-signed certificate. The flag
    # also allows its service worker to install; production TLS is unchanged.
    browser=p.chromium.launch(args=['--ignore-certificate-errors'] if BASE=='https://localhost:8788' else [])
    a=browser.new_context(ignore_https_errors=BASE=='https://localhost:8788',viewport={'width':390,'height':844})
    b=browser.new_context(ignore_https_errors=BASE=='https://localhost:8788',viewport={'width':390,'height':844})
    anonymous=browser.new_context(ignore_https_errors=BASE=='https://localhost:8788')
    assert anonymous.request.get(BASE+'/api/v1/restaurants').status==401
    def invalid_login(name):
        client=ScramClient(['SCRAM-SHA-256'],name,'synthetic-wrong-password')
        started=anonymous.request.post(BASE+'/api/v1/auth/scram/begin',data={'first':client.get_client_first()},headers={'Origin':BASE})
        assert started.status==200
        client.set_server_first(started.json()['server_first'])
        return anonymous.request.post(BASE+'/api/v1/auth/scram/finish',data={'challenge_id':started.json()['challenge_id'],'final':client.get_client_final()},headers={'Origin':BASE})
    bad=invalid_login('tester1');missing=invalid_login('missing-user')
    assert bad.status==missing.status==401 and bad.json()==missing.json()
    pages=[];errors=[]
    for index,context in enumerate([a,b]):
        page=context.new_page();page.on('pageerror',lambda e:errors.append(str(e)))
        page.goto(BASE+'/')
        page.get_by_label('Username',exact=True).fill(fixture['credentials'][index]['username'])
        page.get_by_label('Password',exact=True).fill(fixture['credentials'][index]['password'])
        page.get_by_role('button',name='Sign in',exact=True).click()
        try:
            page.get_by_role('heading',name='Where to tonight?').wait_for()
        except Exception:
            raise AssertionError('Login UI failure: '+page.locator('#notice').inner_text()) from None
        pages.append(page)
    page=pages[0]
    page.get_by_role('button',name='Roll a place',exact=True).click()
    page.get_by_role('heading',name='Synthetic',exact=False).wait_for()
    page.get_by_role('button',name='Accept shared choice',exact=True).click()
    page.get_by_text('Accepted - log an actual meal later',exact=True).wait_for()
    pages[1].reload();pages[1].get_by_text('Accepted - log an actual meal later',exact=True).wait_for()
    page.get_by_role('button',name='Journal',exact=True).click()
    page.get_by_label('Place',exact=True).select_option(fixture['restaurants'][0])
    page.get_by_label('Total bill incl. tax and tip ($)').fill('32.50')
    page.get_by_role('button',name='Save actual meal',exact=True).click()
    page.get_by_text('Bill $32.50 - 2 diners',exact=True).wait_for()
    page.get_by_label('Your rating',exact=True).select_option('5')
    page.get_by_text('Your rating: 5/5',exact=True).wait_for()
    pages[1].get_by_role('button',name='Journal',exact=True).click()
    pages[1].get_by_label('Your rating',exact=True).select_option('3')
    pages[1].get_by_text('Your rating: 3/5',exact=False).wait_for()
    page.reload();page.get_by_role('button',name='Journal',exact=True).click()
    page.get_by_text('Partner rating: 3/5',exact=False).wait_for()
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    page.get_by_label('Note',exact=True).fill('Draft must survive background refresh')
    page.evaluate('render()')
    assert page.get_by_label('Note',exact=True).input_value()=='Draft must survive background refresh'
    page.evaluate('draftWrite')
    page.reload()
    page.get_by_role('button',name='Journal',exact=True).click()
    page.get_by_label('Note',exact=True).wait_for()
    assert page.get_by_label('Note',exact=True).input_value()=='Draft must survive background refresh'
    # Close/reopen a controlled page while offline. No API response is cached by
    # the service worker; bootstrap must recover the actor-scoped device snapshot.
    page.evaluate('navigator.serviceWorker.ready')
    page.reload()
    page.get_by_role('heading',name='Where to tonight?').wait_for()
    a.set_offline(True)
    page.close()
    page=a.new_page();page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto(BASE+'/')
    page.get_by_role('heading',name='Dining journal',exact=True).wait_for()
    assert page.get_by_label('Note',exact=True).input_value()=='Draft must survive background refresh'
    page.get_by_label('Kind',exact=True).select_option('home')
    page.get_by_label('Place',exact=True).select_option('')
    page.get_by_label('Note',exact=True).fill('Synthetic offline entry')
    assert page.get_by_label('Kind',exact=True).input_value()=='home', 'Background refresh lost selected meal kind'
    page.get_by_role('button',name='Save actual meal',exact=True).click()
    page.get_by_text('1 journal entry pending sync.',exact=True).wait_for()
    assert page.get_by_label('Note',exact=True).input_value()==''
    page.reload()
    page.get_by_text('1 journal entry pending sync.',exact=True).wait_for()
    assert page.get_by_label('Note',exact=True).input_value()==''
    a.set_offline(False)
    try:
        page.get_by_text('Synthetic offline entry',exact=True).wait_for()
    except Exception:
        raise AssertionError('Synthetic offline sync failure: '+page.locator('#notice').inner_text()+' queue='+str(page.evaluate('queued()'))) from None
    assert len(page.evaluate('queued()'))==0
    # Multiple foreground triggers share one queue flush and cannot duplicate a
    # meal. The server also enforces operation-id idempotency.
    page.evaluate('Promise.all([sync(),sync(),sync()])')
    assert page.get_by_text('Synthetic offline entry',exact=True).count()==1
    # Several durable entries must survive an expired cookie and a different
    # account signing in on the same device, without crossing actor boundaries.
    a.set_offline(True)
    for i in range(2):
        page.get_by_label('Kind',exact=True).select_option('home')
        page.get_by_label('Place',exact=True).select_option('')
        page.get_by_label('Note',exact=True).fill('Synthetic pending actor entry '+str(i))
        page.get_by_role('button',name='Save actual meal',exact=True).click()
        page.get_by_text(str(i+1)+' journal entr'+('y' if i==0 else 'ies')+' pending sync.',exact=True).wait_for()
    page.close();page=a.new_page();page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto(BASE+'/');page.get_by_text('2 journal entries pending sync.',exact=True).wait_for()
    a.clear_cookies();a.set_offline(False)
    page.get_by_role('heading',name='Welcome to BooFood',exact=True).wait_for()
    assert len(page.evaluate('queued()'))==2
    def switch_sign_in(index):
        page.get_by_label('Username',exact=True).fill(fixture['credentials'][index]['username'])
        page.get_by_label('Password',exact=True).fill(fixture['credentials'][index]['password'])
        page.get_by_role('button',name='Sign in',exact=True).click()
        page.get_by_role('heading',name='Dining journal',exact=True).wait_for()
        page.wait_for_function('me !== null && syncFlight === null')
    switch_sign_in(1)
    assert len(page.evaluate('queued()'))==2
    assert page.evaluate('pending')==0, 'Partner must not flush the original actor queue'
    page.get_by_role('button',name='Settings',exact=True).click()
    page.get_by_role('button',name='Sign out',exact=True).click()
    page.get_by_role('heading',name='Welcome to BooFood',exact=True).wait_for()
    # Keep the journal view as the reauthentication target for this scenario.
    page.evaluate("tab='Journal'")
    switch_sign_in(0)
    for i in range(2):page.get_by_text('Synthetic pending actor entry '+str(i),exact=True).wait_for()
    assert len(page.evaluate('queued()'))==0
    # Commit a real synthetic request, then lose only its response. The durable
    # operation ID must make retry a read of the receipt, not another meal.
    def lose_response(route):
        if route.request.method=='POST':
            response=route.fetch()
            assert response.ok
            route.abort('failed')
        else:route.continue_()
    page.route('**/api/v1/visits',lose_response)
    page.get_by_label('Kind',exact=True).select_option('home')
    page.get_by_label('Place',exact=True).select_option('')
    page.get_by_label('Note',exact=True).fill('Synthetic lost response entry')
    page.get_by_role('button',name='Save actual meal',exact=True).click()
    page.get_by_text('1 journal entry pending sync.',exact=True).wait_for()
    assert len(page.evaluate('queued()'))==1
    page.unroute('**/api/v1/visits',lose_response)
    page.evaluate('sync()')
    page.get_by_text('Synthetic lost response entry',exact=True).wait_for()
    assert page.get_by_text('Synthetic lost response entry',exact=True).count()==1
    assert len(page.evaluate('queued()'))==0
    page.get_by_role('button',name='Places',exact=True).click()
    page.get_by_label('Name',exact=True).fill('Synthetic Added')
    page.get_by_role('button',name='Save place',exact=True).click()
    page.get_by_text('Synthetic Added',exact=True).wait_for()
    if BASE=='https://localhost:8788':
        page.get_by_role('article').filter(has_text='Synthetic Added').get_by_role('button',name='Menu & details',exact=True).click()
        page.get_by_role('dialog').wait_for()
        page.get_by_text('Add or correct a menu item',exact=True).click()
        page.get_by_label('Item name',exact=True).fill('Synthetic mobile bowl')
        page.get_by_label('Item description',exact=True).fill('<b>Plain text source</b>')
        page.get_by_label('Menu item source',exact=True).fill('https://example.com/menu')
        page.get_by_role('button',name='Save menu item',exact=True).click()
        page.get_by_role('heading',name='Synthetic mobile bowl',exact=True).wait_for()
        page.get_by_text('<b>Plain text source</b>',exact=True).wait_for()
        assert page.get_by_role('dialog').locator('b').count()==0
        page.get_by_role('button',name='Edit item',exact=True).click()
        page.get_by_label('Published price ($)',exact=True).fill('12.75')
        page.get_by_role('button',name='Save menu item',exact=True).click()
        page.get_by_role('dialog').get_by_text('$12.75',exact=True).wait_for()
        assert page.get_by_role('dialog').evaluate('(el)=>el.scrollWidth<=el.clientWidth')
        page.get_by_role('button',name='Close restaurant details',exact=True).click()
    assert not errors,errors
    print('Chromium acceptance: two accounts, unauthorized access, shared choice, persisted visit, independent ratings, refresh, offline sync, catalog add, mobile width, no page errors: PASS')
    browser.close()

