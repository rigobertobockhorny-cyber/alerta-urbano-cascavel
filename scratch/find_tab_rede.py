code = open(r'C:\PROJETOS\5-FERRAMENTAS\DEPLOY_NUVEM_ALERTA_URBANO\static\index.html', encoding='utf-8', errors='ignore').read()
import re
matches = [m.start() for m in re.finditer(r'id=["\']tab-rede["\']', code)]
print('tab-rede HTML matches at:', matches)
for m in matches:
    print("="*60)
    print(code[m-50:m+3000])
