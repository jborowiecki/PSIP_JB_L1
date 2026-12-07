"""Test rzeczywistego QtWebEngine, nawigacji i eksportu z bieżącego widoku."""
import argparse
import base64
import json
from pathlib import Path
import time
from unittest.mock import patch

from PyQt6.QtCore import QEventLoop,QPoint
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QDialog,QFileDialog
from pypdf import PdfReader

from mini_qgis.main import create_application
from mini_qgis.gui.dialogs import ExportDialog
from mini_qgis.gui.main_window import ApplicationWindow
from mini_qgis.services.export_service import ExportOptions,export_pdf,page_size


# Uruchamia główny przebieg programu.
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir',type=Path,required=True)
    parser.add_argument('--online',action='store_true')
    args=parser.parse_args()
    args.output_dir.mkdir(parents=True,exist_ok=True)
    app=create_application()
    window=ApplicationWindow(offline=not args.online)
    window.resize(1366,768);window.show()
    workspace=window.workspace;widget=workspace.map_widget
    report={'checks':{},'pdfs':[],'offline':not args.online}
    # Wyznaczam deadline: oblicza time.monotonic() + timeout; dodawanie liczb albo łączenie tekstu/list.
    def wait(predicate,timeout=30):
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents,50)
            if predicate():return
            QTest.qWait(15)
        raise AssertionError('Przekroczono czas: '+str(widget.page.console_errors))
    def javascript(expression):
        result=[];widget.page.runJavaScript(expression,result.append)
        wait(lambda:bool(result));return result[0]
    try:
        # Sprawdzam założenie window.stack.currentIndex() == 0.
        assert window.stack.currentIndex()==0
        window.grab().save(str(args.output_dir/'01_logowanie.png'))
        window.login.username.setText('psip');window.login.password.setText('psip')
        window.login.enter()
        assert window.stack.currentIndex()==1
        wait(lambda:widget.last_state.get('ready') and widget.last_state.get('width',0)>100)
        wait(lambda:workspace.project is not None)
        QTest.qWait(350);app.processEvents()
        report['checks']['login_psip']=True
        report['loaded_layers']=[{'id':l['id'],'features':l['count']} for l in workspace.project['layers']]
        initial=dict(widget.last_state)
        assert any(l['id']=='powiat' for l in initial['visible_layers'])
        assert any(l['id']=='h3_r8' for l in initial['visible_layers'])
        zoom=initial['zoom'];scale=initial['approximate_scale']
        widget.send('zoom_in');wait(lambda:widget.last_state['zoom']>zoom)
        assert widget.last_state['approximate_scale']<scale
        widget.send('zoom_out');wait(lambda:widget.last_state['zoom']==zoom)
        report['checks']['zoom_buttons_and_dynamic_scale']=True
        center=widget.last_state['center']
        javascript('window.miniMap.map.panBy([100,50],{animate:false});true')
        wait(lambda:widget.last_state['center']!=center)
        report['checks']['pan_updates_actual_extent']=True
        widget.send('fit');wait(lambda:abs(widget.last_state['center'][0]-center[0])<.01)
        report['checks']['fit_project_extent']=True
        # Rzeczywiste zdarzenie kursora przekazane przez widżet renderujący WebEngine.
        target=widget.view.focusProxy() or widget.view
        QTest.mouseMove(target,QPoint(max(20,target.width()//3),max(20,target.height()//3)))
        wait(lambda:workspace.last_position is not None)
        assert '°' in workspace.coords.text()
        workspace.crs.setCurrentIndex(1)
        assert ' m' in workspace.coords.text()
        workspace.crs.setCurrentIndex(0)
        report['checks']['mouse_coordinates_4326_and_3857']=True
        # Zapisz widoki obu rozdzielczości okna i panel otwierany bez nakładania treści.
        window.grab().save(str(args.output_dir/'02_mapa_1366.png'))
        workspace.right.show();QTest.qWait(200);app.processEvents()
        assert workspace.analysis.rows and len(workspace.analysis.rows)==66
        # Sprawdzam założenie workspace.map_widget.width() > 500.
        window.grab().save(str(args.output_dir/'03_panel_analizy.png'))
        workspace.right.hide()
        window.resize(1920,1080);QTest.qWait(200);app.processEvents()
        assert workspace.map_widget.width()>500
        window.grab().save(str(args.output_dir/'04_mapa_1920.png'))
        window.resize(1366,768);QTest.qWait(200);app.processEvents()
        # Łączy zdarzenia interfejsu z funkcjami obsługi.
        report['checks']['resize_and_collapsible_analysis_panel']=True
        snapshots=[];widget.snapshot_ready.connect(snapshots.append)
        # Zleca pobranie obrazu mapy i ustawia limit oczekiwania.
        def capture(quality='standard'):
            snapshots.clear();assert widget.capture(quality)
            wait(lambda:bool(snapshots))
            return snapshots[0]
        # Zmiana widoczności musi zostać odzwierciedlona w obrazie i metadanych PDF.
        # Wywołuje funkcję lub metodę widget.send.
        widget.send('visibility',{'id':'h3_r8','visible':False})
        widget.send('visibility',{'id':'h3_r7','visible':True})
        wait(lambda:any(l['id']=='h3_r7' for l in widget.last_state['visible_layers']))
        report['checks']['existing_layer_visibility']=True
        if args.online:
            wait(lambda:not widget.last_state.get('tile_loading'),timeout=30)
        for index,(format_,quality) in enumerate([('A4 poziomo','standard'),('A4 pionowo','high'),('A3 poziomo','high')],1):
            if index==2:
                widget.send('zoom_in');wait(lambda:widget.last_state['zoom']>zoom)
            snapshot=capture(quality)
            image=base64.b64decode(snapshot['image'].split(',',1)[1])
            (args.output_dir/f'mapa_eksport_{index}.png').write_bytes(image)
            options=ExportOptions(page_format=format_,quality=quality)
            target=args.output_dir/f'Mapa_Sochaczew_H3_{index}.pdf'
            export_pdf(target,image,snapshot['state'],options)
            pdf=PdfReader(target);assert len(pdf.pages)==1
            expected=page_size(format_)
            assert abs(float(pdf.pages[0].mediabox.width)-expected[0])<.01
            assert abs(float(pdf.pages[0].mediabox.height)-expected[1])<.01
            metadata=json.loads(pdf.metadata.subject.split('; ',1)[1])
            assert metadata['bounds']==snapshot['state']['bounds']
            assert {l['id'] for l in metadata['visible_layers']}=={'h3_r7','powiat'}
            text=pdf.pages[0].extract_text()
            assert 'LEGENDA' in text and 'EPSG:3857' in text
            assert 'Wyloguj' not in text and 'Dodaj warstwę' not in text
            # Dodaje jeden element na końcu listy.
            report['pdfs'].append({'file':str(target),'format':format_,'factor':snapshot['factor'],
                                   'bounds':snapshot['state']['bounds'],'zoom':snapshot['state']['zoom'],
                                   'visible_layers':metadata['visible_layers'],'bytes':target.stat().st_size})
        # Sprawdzam założenie report['pdfs'][0]['bounds'] != report['pdfs'][1]['bounds'].
        assert report['pdfs'][0]['bounds']!=report['pdfs'][1]['bounds']
        report['checks']['pdf_real_current_extent_visibility_and_formats']=True
        report['checks']['high_quality_double_resolution']=report['pdfs'][1]['factor']==2
        # Anulowanie systemowego zapisu nie uruchamia przechwytywania i nie tworzy pliku.
        with patch.object(ExportDialog,'exec',return_value=QDialog.DialogCode.Accepted), \
             patch.object(QFileDialog,'getSaveFileName',return_value=('','')):
            workspace.start_export()
            assert workspace.export_pending is None and not workspace.export_busy
        report['checks']['cancel_save']=True
        dialog=ExportDialog(widget.last_state,window);dialog.reject()
        assert dialog.result()==QDialog.DialogCode.Rejected
        assert not widget.page.console_errors,widget.page.console_errors
        window.logout();assert window.stack.currentIndex()==0
        window.login.username.setText('psip');window.login.password.setText('psip')
        window.login.enter();wait(lambda:widget.last_state.get('ready'))
        report['checks']['no_javascript_errors']=True
        report['checks']['offline_export_available']=not args.online
        (args.output_dir/'wyniki_testow.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps(report,ensure_ascii=True),flush=True)
    finally:
        # Zamyka dany zasób, okno albo strumień.
        window.close();app.processEvents();app.quit()


# Uruchamia program przy bezpośrednim wywołaniu pliku.
if __name__=='__main__':
    main()
