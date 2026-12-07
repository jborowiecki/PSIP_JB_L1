import base64
import json
from pathlib import Path
import time
from unittest.mock import patch
from PyQt6.QtCore import QEventLoop
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QInputDialog, QDialog, QDialogButtonBox
from mini_qgis.main import create_application
from mini_qgis.gui.main_window import ApplicationWindow
from mini_qgis.services.editing_service import definition
from mini_qgis.services.export_service import ExportOptions, export_pdf

app=create_application();window=ApplicationWindow(offline=True);window.show();w=window.workspace;m=w.map_widget
out=Path('qa');out.mkdir(exist_ok=True)
import sys,traceback
sys.excepthook=lambda *args:(out/'failure.txt').write_text(''.join(traceback.format_exception(*args)),encoding='utf-8')
report={}
errors=[]
# Łączy zdarzenia interfejsu z funkcjami obsługi.
m.failure.disconnect();m.failure.connect(errors.append)
def wait(predicate,timeout=60):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents,50)
        if errors:raise AssertionError(str(errors))
        if predicate():return
        QTest.qWait(20)
    window.grab().save(str(out/'failure.png'))
    raise AssertionError('Timeout '+str(m.page.console_errors))
def js(code):
    value=[];m.page.runJavaScript(code,value.append);wait(lambda:len(value)>0);return value[0]
try:
    window.login.username.setText('psip');window.login.password.setText('psip')
    window.login.enter();wait(lambda:m.last_state.get('ready') and w.project)
    report['layers']=[(l['id'],l['count']) for l in w.project['layers']]
    original=js("window.miniMap.registry.get('h3_r8').definition.geojson.features.map(f=>f.properties.ipt)")
    w.right.show();slider=w.analysis.controls['ot_skdr_l'];slider.setValue(-100)
    wait(lambda:'Przeliczono' in w.analysis.result.text())
    wait(lambda:js("window.miniMap.registry.get('h3_r8').definition.geojson.features.map(f=>f.properties.ipt)")!=original)
    changed=js("window.miniMap.registry.get('h3_r8').definition.geojson.features.map(f=>f.properties.ipt)")
    assert original!=changed
    report['slider_recalculates_real_map']=True
    (out/'progress.json').write_text(json.dumps(report),encoding='utf-8')
    w.analysis.reset();wait(lambda:not w.analysis_running and not w.analysis_timer.isActive())
    wait(lambda:max(abs(a-b) for a,b in zip(js("window.miniMap.registry.get('h3_r8').definition.geojson.features.map(f=>f.properties.ipt)"),original))<1e-12)
    report['reset_restores_original_scores']=True
    (out/'progress.json').write_text(json.dumps(report),encoding='utf-8')
    w.attribute_table();dialog=w.dialogs[-1]
    from PyQt6.QtWidgets import QTableView,QLineEdit
    table=dialog.findChild(QTableView);query=dialog.findChild(QLineEdit)
    # Sprawdzam założenie table.model().rowCount() == 0.
    query.setText('not_a_real_feature');assert table.model().rowCount()==0
    query.setText('');assert table.model().rowCount()>0
    table.selectRow(0)
    for button in dialog.findChildren(__import__('PyQt6.QtWidgets',fromlist=['QPushButton']).QPushButton):
        if button.text().startswith('Zoom'):button.click()
    wait(lambda:m.last_state.get('zoom',0)>10);dialog.close()
    report['attribute_filter_and_feature_zoom']=True
    (out/'progress.json').write_text(json.dumps(report),encoding='utf-8')
    features=[dict(type='Feature',geometry=dict(type='Point',coordinates=[20.25,52.25]),properties=dict(nazwa='Test',value=5)),dict(type='Feature',geometry=dict(type='LineString',coordinates=[[20.2,52.2],[20.3,52.3]]),properties=dict(nazwa='Linia',value=10))]
    layer=definition(features,'Test importu',key='qa_layer');w.add_definition(layer)
    wait(lambda:js("window.miniMap.registry.has('qa_layer')"))
    style=dict(color='#123456',low='#ffffff',high='#ff0000',minimum=0,maximum=10,field='value',weight=3,opacity=.8,classes=4)
    layer['style']=style;m.send('style',dict(id='qa_layer',style=style))
    wait(lambda:any(l.get('style') for l in m.last_state['visible_layers']))
    assert js("window.miniMap.registry.get('qa_layer').leaflet.getLayers()[0].options.color")=='#123456'
    report['styles_applied_to_vector_map']=True
    keys=[l['id'] for l in w.project['layers']];w.reorder_layers(list(reversed(keys)))
    wait(lambda:js("[...window.miniMap.registry.keys()]")==list(reversed(keys)))
    report['drawing_order']=True
    (out/'progress.json').write_text(json.dumps(report),encoding='utf-8')
    m.send('mode',{'mode':'measure'});js("window.miniMap.map.fire('click',{latlng:L.latLng(52.25,20.25)});window.miniMap.map.fire('click',{latlng:L.latLng(52.25,20.26)});true")
    wait(lambda:'km)' in w.state.text());assert 'm (' in w.state.text()
    report['map_distance_measurement']=w.state.text()
    m.send('mode',{'mode':''})
    with patch.object(QInputDialog,'getText',return_value=('Punkt kontrolny',True)):
        w.map_event(json.dumps(dict(type='point',lon=20.25,lat=52.25)))
    wait(lambda:js("window.miniMap.registry.has('user_points')"));assert len(w.points)==1
    report['point_creation_on_map']=True
    w.toggle_theme();assert w.dark;w.toggle_theme();assert not w.dark
    report['theme_toggle']=True
    # Łączy zdarzenia interfejsu z funkcjami obsługi.
    snapshots=[];m.snapshot_ready.connect(snapshots.append)
    m.send('fit');wait(lambda:js('!window.miniMap.state().moving'));assert m.capture('high');wait(lambda:len(snapshots)>0)
    shot=snapshots[0];png=base64.b64decode(shot['image'].split(',',1)[1]);(out/'mapa.png').write_bytes(png)
    export_pdf(out/f'mapa_{int(time.time())}.pdf',png,shot['state'],ExportOptions())
    report['pdf_with_custom_vectors_and_style']=True
    w.right.show();window.resize(1480,900);QTest.qWait(250);app.processEvents();window.grab().save(str(out/'aplikacja.png'))
    assert not m.page.console_errors,m.page.console_errors
    report['javascript_errors']=m.page.console_errors
    window.logout();assert window.stack.currentIndex()==0
    report['logout']=True
    if sys.stdout: print(json.dumps(report,ensure_ascii=True),flush=True)
    (out/'wyniki.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
finally:
    # Zamyka dany zasób, okno albo strumień.
    window.close();app.processEvents();app.quit()
