// Both report entry points share the reviewed slide geometry and a public PPTX writer.
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';

export function slidePage(pages) {
  const slide={items:[],speakerNotes:{text:''}};
  pages.push(slide);
  return slide;
}
export function slideText(slide,value,x,y,w,h,size=22,color='#222222',bold=false) {
  slide.items.push({kind:'text',value:String(value),x,y,w,h,size,color,bold});
}
export function slideTable(slide,values,widths,x,y,h,size,headerSize=size) {
  slide.items.push({kind:'table',values,widths,x,y,h,size,headerSize});
}
export function slidePicture(slide,file,sha256,caption,rect) {
  slide.items.push({kind:'image',file,sha256,caption,x:rect.left,y:rect.top,w:rect.width,h:rect.height});
}
export function writeSlides(template,output,pages) {
  const python=process.env.QCAL_REPORT_PYTHON||process.env.RUNTIME_PYTHON||'python';
  const script=fileURLToPath(new URL('./write_report_slides.py',import.meta.url));
  const p=spawnSync(python,['-B','-X','utf8',script,template,output],{
    input:JSON.stringify(pages),encoding:'utf8',maxBuffer:2*1024*1024,windowsHide:true,
  });
  if(p.error)throw p.error;
  if(p.status!==0)throw Error('PowerPoint generation failed: '+(p.stderr||p.stdout).slice(-2000));
  return JSON.parse(p.stdout);
}
