# Arranque: los archivos del generador están dentro de repo-github.zip
# (salvo build/generador.py y build/404-plantilla.html, que mandan si existen).
# Se descomprime, se corre el generador real y se publica _site.
import os, runpy, shutil, sys, zipfile
shutil.rmtree('_zip', ignore_errors=True)
zipfile.ZipFile('repo-github.zip').extractall('_zip')
# Versiones nuevas en texto (se editan directo en GitHub): reemplazan a las del zip
for nuevo, dentro in [('build/generador.py', '_zip/build/generar.py'), ('build/404-plantilla.html', '_zip/build/404.html')]:
    if os.path.exists(nuevo):
        shutil.copy(nuevo, dentro)
sys.argv = ['_zip/build/generar.py'] + sys.argv[1:]
runpy.run_path('_zip/build/generar.py', run_name='__main__')
shutil.rmtree('_site', ignore_errors=True)
shutil.move('_zip/_site', '_site')
# La página puente del zip trae la dirección vieja: se reemplaza por la actual (SITE_URL)
site = os.environ.get('SITE_URL', '').rstrip('/')
if site:
    p = '_site/index.html'
    t = open(p, encoding='utf-8').read()
    open(p, 'w', encoding='utf-8').write(t.replace('https://pablobentivegne.github.io/sanbernardofutbol', site))
