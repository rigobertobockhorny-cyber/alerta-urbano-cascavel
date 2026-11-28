import re

code = open(r'C:\PROJETOS\5-FERRAMENTAS\DEPLOY_NUVEM_ALERTA_URBANO\static\index.html', encoding='utf-8', errors='ignore').read()
matches = re.findall(r'<div[^>]*id=["\']tab-pets["\'][^>]*>([\s\S]{1,4000})', code)
if matches:
    print("Found tab-pets container:")
    print(matches[0][:3000])
else:
    print("Not found by regex, searching for button pills in history...")
    pills = re.findall(r'<button[^>]*class=["\'][^"\']*(?:pill|btn-filtro|filter)[^"\']*["\'][^>]*>([^<]+)</button>', code)
    print("Buttons found in code:", set(pills[:50]))
