code = open(r'C:\PROJETOS\5-FERRAMENTAS\DEPLOY_NUVEM_ALERTA_URBANO\static\index.html', encoding='utf-8', errors='ignore').read()
import re
for fn in ['compartilharBannerWhatsApp', 'baixarBannerCard', 'whatsapp.com', 'api.whatsapp']:
    m = [i.start() for i in re.finditer(fn, code, re.I)]
    print(f"'{fn}' found at:", m)
    for pos in m[:2]:
        print("="*40)
        print(code[max(0, pos-100):min(len(code), pos+600)])
