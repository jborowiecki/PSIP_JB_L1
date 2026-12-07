"""Eksport samej mapy i kartografii do PDF, niezależny od widżetów Qt."""
from dataclasses import dataclass
from datetime import datetime
import io
import json
import math
import os
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A3, A4, landscape, portrait
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas


@dataclass
class ExportOptions:
    title: str = 'Mapa przejezdności terenu — powiat sochaczewski'
    page_format: str = 'A4 poziomo'
    quality: str = 'standard'
    title_enabled: bool = True
    legend: bool = True
    scale: bool = True
    # Deklaruję north z adnotacją typu bool i wartością: wartość True.
    north: bool = True
    crs: bool = True


# Zwraca wymiary wybranego arkusza PDF w punktach typograficznych.
def page_size(name):
    return {'A4 poziomo': landscape(A4), 'A4 pionowo': portrait(A4), 'A3 poziomo': landscape(A3)}[name]


# Dobiera czytelną długość podziałki z szeregu 1, 2, 5 razy potęga dziesięciu.
def nice_distance(limit):
    if not math.isfinite(limit) or limit <= 0:
        raise ValueError('Niepoprawna skala mapy.')
    exponent = 10 ** math.floor(math.log10(limit))
    return max(v * exponent for v in [1, 2, 5] if v * exponent <= limit)


# Wyznacza skalę i długość podziałki dla wydruku PDF.
def scale_geometry(state, drawn_width):
    """Skala przy środku mapy, uwzględnia fizyczny rozmiar na stronie PDF."""
    meters_per_point = state['meters_per_css_pixel'] * state['width'] / drawn_width
    bar_meters = nice_distance(meters_per_point * drawn_width * .22)
    return {'meters': bar_meters, 'points': bar_meters / meters_per_point,
            'denominator': meters_per_point * 72 / .0254}


# Rejestruje czcionkę z polskimi znakami i zwraca jej nazwę.
def _font():
    if 'MiniQGIS' not in pdfmetrics.getRegisteredFontNames():
        candidates = [Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts/arial.ttf',
                      Path('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf')]
        candidate = next((p for p in candidates if p.exists()), None)
        if not candidate:
            raise RuntimeError('Nie znaleziono czcionki obsługującej polskie znaki (Arial lub DejaVu Sans).')
        pdfmetrics.registerFont(TTFont('MiniQGIS',str(candidate)))
    return 'MiniQGIS'


# Rysuje napis w PDF i w razie potrzeby zmniejsza albo skraca go do dostępnej szerokości.
def _text(pdf, text, x, y, size=9, width=None):
    pdf.setFont(_font(), size)
    if width:
        while pdfmetrics.stringWidth(text,_font(),size) > width and size > 7:
            size -= .25
        pdf.setFont(_font(),size)
        if pdfmetrics.stringWidth(text,_font(),size)>width:
            while pdfmetrics.stringWidth(text+'…',_font(),size)>width:
                text=text[:-1]
            text+='…'
    pdf.drawString(x,y,text)


# Układa obraz mapy i elementy kartograficzne na stronie PDF.
def make_pdf(image_bytes, state, options):
    if not state.get('ready') or state.get('width',0)<=0 or state.get('height',0)<=0:
        raise ValueError('Nie ma gotowego widoku mapy do eksportu.')
    size=page_size(options.page_format)
    output=io.BytesIO()
    pdf=canvas.Canvas(output,pagesize=size,pageCompression=1)
    pdf.setTitle(options.title)
    pdf.setAuthor('Mini QGIS — PSIP')
    pdf.setSubject('Bieżący widok mapy; '+json.dumps({k:state.get(k) for k in ['bounds','zoom','center','visible_layers','map_crs']},ensure_ascii=False))
    page_w,page_h=size
    margin=28
    ipt_layers=[layer for layer in state['visible_layers'] if layer['kind']=='ipt' and not layer.get('style')]
    boundaries=[layer for layer in state['visible_layers'] if layer['kind']=='boundary' and not layer.get('style')]
    custom_layers=[layer for layer in state['visible_layers'] if layer not in ipt_layers and layer not in boundaries]
    has_legend=options.legend and bool(ipt_layers or boundaries or custom_layers)
    legend_width=132 if has_legend else 0
    header=48 if options.title_enabled else 12
    footer=80 if options.scale else 58
    available_w=page_w-2*margin-legend_width
    available_h=page_h-margin-header-footer
    ratio=state['width']/state['height']
    width=min(available_w,available_h*ratio)
    height=width/ratio
    left=margin+(available_w-width)/2
    bottom=footer+(available_h-height)/2
    # Ustawia kolor wypełnienia.
    pdf.setFillColor(colors.HexColor('#173e34'))
    if options.title_enabled:
        _text(pdf,options.title,margin,page_h-margin,16,page_w-2*margin)
        _text(pdf,'Powiat sochaczewski  |  zapis aktualnego widoku',margin,page_h-margin-17,9)
    pdf.drawImage(ImageReader(io.BytesIO(image_bytes)),left,bottom,width,height,mask='auto')
    pdf.setStrokeColor(colors.HexColor('#c9d4ce'))
    pdf.setLineWidth(.6)
    # Na obiekcie PDF rysuje prostokąt, a na widżecie Qt odczytuje jego obszar.
    pdf.rect(left,bottom,width,height)
    if options.north:
        x,y=left+width-21,bottom+height-28
        pdf.setFillColor(colors.white);pdf.roundRect(x-14,y-22,28,40,5,fill=1,stroke=0)
        pdf.setFillColor(colors.HexColor('#173e34'))
        _text(pdf,'N',x-3,y+7,10)
        path=pdf.beginPath();path.moveTo(x,y+2);path.lineTo(x-5,y-14);path.lineTo(x,y-10);path.lineTo(x+5,y-14);path.close()
        pdf.drawPath(path,fill=1,stroke=0)
    if has_legend:
        x=page_w-margin-legend_width+16;y=page_h-margin-header
        pdf.setFillColor(colors.HexColor('#173e34'));_text(pdf,'LEGENDA',x,y,10)
        y-=23
        for layer in ipt_layers:
            _text(pdf,layer['title'],x,y,8,legend_width-18);y-=14
        if ipt_layers:
            # Rysuje napis w PDF i w razie potrzeby zmniejsza albo skraca go do dostępnej szerokości.
            _text(pdf,'IPT · skala nieliniowa',x,y,8);y-=14
            for i in range(100):
                t=1-2*i/99
                rgb=(1,1+t,1+t) if t<=0 else (1-t,1,1-t)
                pdf.setFillColor(colors.Color(*rgb));pdf.rect(x,y-i*1.25,13,1.5,fill=1,stroke=0)
            pdf.setFillColor(colors.HexColor('#34473d'))
            threshold=state.get('threshold',.0001)
            for value,label in [(1,'+1'),(.01,'+0,01'),(0,'0'),(-.01,'−0,01'),(-1,'−1')]:
                position=(1+math.copysign(math.log1p(abs(value)/threshold),value)/math.log1p(1/threshold))/2
                _text(pdf,label,x+21,y-(1-position)*124-3,8)
            y-=151
        if boundaries:
            pdf.setStrokeColor(colors.HexColor('#263f36'));pdf.rect(x,y-8,13,9,fill=0,stroke=1)
            _text(pdf,'Granica powiatu',x+20,y-7,8)
        for layer in custom_layers:
            if y < bottom + 34:
                _text(pdf,'Dalsze warstwy: patrz panel aplikacji',x,y,7,legend_width-18)
                break
            style=layer.get('style') or {}
            _text(pdf,layer['title'],x,y,8,legend_width-18);y-=14
            if style.get('field'):
                low=colors.HexColor(style['low']);high=colors.HexColor(style['high'])
                for i in range(50):
                    t=i/49
                    if style.get('classes',0)>1:t=min(style['classes']-1,int(t*style['classes']))/(style['classes']-1)
                    pdf.setFillColor(colors.Color(low.red+(high.red-low.red)*t,low.green+(high.green-low.green)*t,low.blue+(high.blue-low.blue)*t))
                    pdf.rect(x+i*1.5,y-7,1.6,8,fill=1,stroke=0)
                pdf.setFillColor(colors.HexColor('#34473d'));y-=20
                # Rysuje napis w PDF i w razie potrzeby zmniejsza albo skraca go do dostępnej szerokości.
                _text(pdf,f"{style['minimum']:g} ... {style['maximum']:g}",x,y,7,legend_width-18);y-=12
                _text(pdf,style['field'],x,y,7,legend_width-18);y-=18
            else:
                # Ustawia kolor wypełnienia.
                pdf.setFillColor(colors.HexColor(style.get('color','#247ba0')));pdf.rect(x,y-5,14,8,fill=1,stroke=0);y-=22
    # Ustawia kolor wypełnienia.
    pdf.setFillColor(colors.HexColor('#34473d'))
    if options.scale:
        scale=scale_geometry(state,width)
        bar_x,bar_y=left,51
        pdf.setFillColor(colors.HexColor('#173e34'));pdf.rect(bar_x,bar_y,scale['points']/2,4,fill=1,stroke=1)
        pdf.setFillColor(colors.white);pdf.rect(bar_x+scale['points']/2,bar_y,scale['points']/2,4,fill=1,stroke=1)
        pdf.setFillColor(colors.HexColor('#34473d'))
        distance=f"{scale['meters']/1000:g} km" if scale['meters']>=1000 else f"{scale['meters']:g} m"
        _text(pdf,'0',bar_x,bar_y-11,7);_text(pdf,distance,bar_x+scale['points']-12,bar_y-11,7)
        _text(pdf,f"Skala przy środku mapy ok. 1:{scale['denominator']:,.0f}".replace(',',' '),bar_x,bar_y+11,8)
    if options.crs:
        _text(pdf,'Mapa: EPSG:3857  |  granice zasięgu: WGS 84',margin,page_h-margin-header+4,7)
    sources=[]
    if state.get('basemap_visible'):
        sources.append('© OpenStreetMap contributors')
    if state['visible_layers']:
        sources.append('Dane: istniejące wyniki BDOT10K / GUGiK')
    _text(pdf,' · '.join(sources) or 'Widok mapy bez widocznych warstw',margin,23,7,page_w-2*margin)
    note='Podkład internetowy niedostępny / niekompletny.' if state.get('offline') or state.get('basemap_incomplete') else 'Mini QGIS · PSIP'
    _text(pdf,note,margin,12,7,page_w-2*margin)
    pdf.setFont(_font(),7);pdf.drawRightString(page_w-margin,12,datetime.now().strftime('%d.%m.%Y %H:%M'))
    # Kończy stronę PDF.
    pdf.showPage();pdf.save()
    return output.getvalue()


# Zapisuje PDF bez nadpisywania istniejącego pliku.
def export_pdf(target, image_bytes, state, options):
    path=Path(target)
    if path.suffix.lower()!='.pdf':
        path=path.with_suffix('.pdf')
    payload=make_pdf(image_bytes,state,options)
    # Nie nadpisujemy wcześniejszych plików. Tryb xb sprawdza to atomowo.
    with path.open('xb') as stream:
        try:
            stream.write(payload)
        except Exception:
            stream.close()
            path.unlink(missing_ok=True)
            raise
    # Kończę tę funkcję i zwracam: wyrażenie path.
    return path
