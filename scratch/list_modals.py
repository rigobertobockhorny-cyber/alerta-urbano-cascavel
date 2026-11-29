code = open(r'C:\PROJETOS\5-FERRAMENTAS\DEPLOY_NUVEM_ALERTA_URBANO\static\index.html', encoding='utf-8', errors='ignore').read()
import re
modals = re.findall(r'<div[^>]*id=["\'](modal-[a-zA-Z0-9_-]+)["\']', code)
print('Modals count:', len(modals))
for m in sorted(set(modals)):
    print('  -', m)
