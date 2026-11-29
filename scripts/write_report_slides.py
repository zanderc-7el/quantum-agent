"""Write the reviewed red slide layout with python-pptx; input is the local report model."""
import hashlib
import io
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
version = sys.version_info[:2]
deps = ROOT / ('.document_deps' if version == (3, 12) else f'.document_deps_py{version[0]}{version[1]}')
if deps.is_dir():
    sys.path.insert(0, str(deps))
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Pt
from PIL import Image
from render_report_previews import render_previews

TEMPLATE = '731c954096ea62e8c3d49f9757ac54a5e2b2a4ce4006b0ec0502d6041eafd52b'

def px(n):
    return round(float(n)*9525)

def set_text(frame, text, size, color, bold):
    frame.text = str(text)
    frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    frame.word_wrap = True
    for p in frame.paragraphs:
        for run in p.runs:
            font = run.font
            font.name = '微软雅黑'
            font.size = Pt(float(size)*.75)
            font.color.rgb = RGBColor.from_string(color.lstrip('#'))
            font.bold = bold
            east_asian = OxmlElement('a:ea')
            east_asian.set('typeface', '微软雅黑')
            run._r.get_or_add_rPr().append(east_asian)

def add_table(slide, spec):
    vals, widths = spec['values'], spec['widths']
    table = slide.shapes.add_table(len(vals),len(widths),px(spec['x']),px(spec['y']),px(sum(widths)),px(spec['h'])).table
    for j, width in enumerate(widths):
        table.columns[j].width = px(width)
    for i, row in enumerate(vals):
        for j, value in enumerate(row):
            cell = table.cell(i,j)
            cell.margin_left,cell.margin_right,cell.margin_top,cell.margin_bottom = map(px,(10,8,6,6))
            cell.fill.solid()
            cell.fill.fore_color.rgb = RGBColor.from_string('F7E9E8' if i==0 else 'FFFFFF')
            set_text(cell.text_frame,value,spec['headerSize'] if i==0 else spec['size'],'962222' if i==0 else '222222',i==0)
            props=cell._tc.get_or_add_tcPr()
            for side in ('lnL','lnR','lnT','lnB'):
                border=OxmlElement('a:'+side)
                border.set('w',str(px(1)))
                fill=OxmlElement('a:solidFill')
                color=OxmlElement('a:srgbClr');color.set('val','DDDDDD')
                fill.append(color);border.append(fill);props.insert(0,border)

def write(template, output, pages):
    source=template.read_bytes()
    if hashlib.sha256(source).hexdigest()!=TEMPLATE:
        raise ValueError('Unexpected slide master')
    prs=Presentation(io.BytesIO(source))
    layout=prs.slides[0].slide_layout
    ids=prs.slides._sldIdLst
    for old in list(ids):
        prs.part.drop_rel(old.rId)
        ids.remove(old)
    for spec in pages:
        slide=prs.slides.add_slide(layout)
        for sh in list(slide.shapes):
            slide.shapes._spTree.remove(sh._element)
        for item in spec['items']:
            if item['kind']=='table':
                add_table(slide,item)
                continue
            x,y,w,h=(item[k] for k in ('x','y','w','h'))
            if item['kind']=='text':
                frame=slide.shapes.add_textbox(*map(px,(x,y,w,h))).text_frame
                frame.margin_left=frame.margin_right=frame.margin_top=frame.margin_bottom=0
                set_text(frame,item['value'],item['size'],item['color'],item['bold'])
            elif item['kind']=='image':
                data=Path(item['file']).read_bytes()
                if hashlib.sha256(data).hexdigest()!=item['sha256']:
                    raise ValueError('Source image changed after snapshot check')
                with Image.open(io.BytesIO(data)) as img: width,height=img.size
                scale=min(w/width,h/height)
                iw,ih=width*scale,height*scale
                image=slide.shapes.add_picture(io.BytesIO(data),*map(px,(x+(w-iw)/2,y+(h-ih)/2,iw,ih)))
                image._element.nvPicPr.cNvPr.set('descr',item['caption'])
            else:
                raise ValueError('Unknown slide item')
        slide.notes_slide.notes_text_frame.text=spec['speakerNotes']['text']
    prs.save(str(output))
    reloaded=Presentation(output)
    if len(reloaded.slides)!=len(pages): raise ValueError('PPTX round-trip lost slides')
    for slide,spec in zip(reloaded.slides,pages):
        if slide.notes_slide.notes_text_frame.text!=spec['speakerNotes']['text']:
            raise ValueError('PPTX round-trip lost notes')
    return {'slideCount':len(pages),'roundTripPassed':True,'preview':render_previews(output,len(pages))}

if __name__=='__main__':
    result=write(Path(sys.argv[1]),Path(sys.argv[2]),json.load(sys.stdin))
    print(json.dumps(result))
