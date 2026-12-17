"""Translate only public application descriptions; keep source and cache."""
import json,pathlib,re,hashlib,sys,os
ROOT=pathlib.Path(__file__).resolve().parents[1]
OUT=ROOT/'site'/'catalog.json'
CACHE=ROOT/'site'/'translations.json'
MODEL='Helsinki-NLP/opus-mt-en-zh'
FALLBACK={
 'AltStore':'适用于未越狱设备的第三方应用商店，可安装 Delta 及其他 IPA 应用。',
 'Delta':'在 iPhone 上体验经典游戏的多平台模拟器。',
 'Clip':'轻松管理剪贴板历史记录。',
 'UTM':'适用于 iOS 的虚拟机工具，支持 JIT。',
 'UTM SE':'适用于 iOS 的虚拟机工具，无需 JIT。'
}
def chinese(s):return bool(re.search(r'[\u3400-\u9fff]',s))
def key(s):return hashlib.sha256((MODEL+'\0'+s).encode()).hexdigest()
def read_cache():
    try:return json.loads(CACHE.read_text())
    except (OSError,ValueError):return {}
def source(a):return str(a.get('descriptionOriginal') or a.get('description') or '').strip()[:1200]
def chunks(s):
    words=re.split(r'\s+',s)
    result=[];buf=''
    for w in words:
        if len(buf)+len(w)>300 and buf:
            result.append(buf);buf=''
        buf=(buf+' '+w).strip()
    if buf:result.append(buf)
    return result
def model_translate():
    from transformers import MarianMTModel,MarianTokenizer
    import torch
    torch.set_num_threads(2)
    tok=MarianTokenizer.from_pretrained(MODEL)
    model=MarianMTModel.from_pretrained(MODEL).eval()
    def translate(s):
        result=[]
        for chunk in chunks(s):
            ins=tok(chunk,return_tensors='pt',truncation=True,max_length=384)
            with torch.inference_mode():out=model.generate(**ins,max_new_tokens=384,num_beams=3)
            result.append(tok.decode(out[0],skip_special_tokens=True))
        result=' '.join(result).strip()
        if not chinese(result):raise ValueError('no Chinese output')
        return result
    return translate
def main():
    data=json.loads(OUT.read_text());cache=read_cache()
    pending=[a for a in data['apps'] if not a.get("summaryZh") and source(a) and not chinese(source(a)) and key(source(a)) not in cache]
    if '--needs-model' in sys.argv:
        print('yes' if pending else 'no');return
    translate=None
    if pending:
        try:translate=model_translate()
        except Exception as ex:print('Translation model unavailable:',type(ex).__name__)
    for a in data['apps']:
        original=source(a);a['descriptionOriginal']=original
        fallback=a.get('description','')
        if a.get('summaryZh') and chinese(a['summaryZh']):
            a['descriptionZh']=a['summaryZh'];a['translationState']='summary'
        elif original and chinese(original):
            a['descriptionZh']=original;a['translationState']='original_zh'
        elif original and key(original) in cache and chinese(str(cache[key(original)])):
            a['descriptionZh']=cache[key(original)];a['translationState']='machine'
        else:
            result=''
            if original and translate:
                try:result=translate(original)
                except Exception as ex:print(a['name'],'translation failed',type(ex).__name__)
            if result:
                cache[key(original)]=result;a['descriptionZh']=result;a['translationState']='machine'
            elif chinese(fallback) or a['name'] in FALLBACK:
                a['descriptionZh']=fallback if chinese(fallback) else FALLBACK[a['name']];a['translationState']='summary'
            else:
                a['descriptionZh']='';a['translationState']='unavailable'
    data['translationModel']=MODEL
    OUT.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
    CACHE.write_text(json.dumps(cache,ensure_ascii=False,indent=2)+'\n')
    print('Chinese descriptions:',sum(bool(a.get('descriptionZh')) for a in data['apps']),'/',len(data['apps']))
if __name__=='__main__':main()

