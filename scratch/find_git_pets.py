import os, subprocess

cmd = 'git -C "C:\\PROJETOS\\5-FERRAMENTAS\\DEPLOY_NUVEM_ALERTA_URBANO" log -S "Final Feliz" -p -n 1'
res = subprocess.run(cmd, shell=True, capture_output=True, text=True)
if res.stdout:
    print("Found 'Final Feliz' in git history:")
    for line in res.stdout.splitlines()[:60]:
        print(line)
else:
    print("Searching for 'Denúncia' or 'Resgate' in git commits:")
    cmd2 = 'git -C "C:\\PROJETOS\\5-FERRAMENTAS\\DEPLOY_NUVEM_ALERTA_URBANO" log --grep="Pets" --oneline -n 10'
    res2 = subprocess.run(cmd2, shell=True, capture_output=True, text=True)
    print(res2.stdout)
