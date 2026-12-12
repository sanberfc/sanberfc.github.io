# Arranque: los archivos del generador están dentro de repo-github.zip.
# Se descomprime, se actualiza la página puente y se corre el generador real.
import os, runpy, shutil, sys, zipfile
shutil.rmtree('_zip', ignore_errors=True)
zipfile.ZipFile('repo-github.zip').extractall('_zip')
shutil.copy('_zip/index.html', 'index.html')
sys.argv = ['_zip/build/generar.py'] + sys.argv[1:]
runpy.run_path('_zip/build/generar.py', run_name='__main__')
shutil.rmtree('_site', ignore_errors=True)
shutil.move('_zip/_site', '_site')
