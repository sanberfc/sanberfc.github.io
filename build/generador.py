#!/usr/bin/env python3
"""Arma los links cortos de San Bernardo FC con vista previa (GitHub Pages).

Lee la lista de jugadores y partidos de la web de Apps Script (.../exec?api=links)
y genera, en _site/:
  /j/<apellido-nombre>/   ficha de un jugador
  /p/<PARTIDO_ID>/        ficha de un partido
  /<seccion>/             rankings, palmares, temporadas, etc.
Cada página tiene su título, descripción e imagen para WhatsApp/Instagram/Facebook
y redirige a la página puente (index.html), que abre la web.

Uso:  python build/generar.py            (baja los datos de la web)
      python build/generar.py datos.json (usa un archivo local, para probar)
Variables: WEB_URL (deploy de Apps Script), SITE_URL (dirección pública del sitio).
"""
import html, json, os, re, shutil, sys, unicodedata, urllib.request, io
from PIL import Image, ImageDraw, ImageFont, ImageOps

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
OUT = os.path.join(RAIZ, '_site')
WEB_URL = os.environ.get('WEB_URL') or 'https://script.google.com/macros/s/AKfycbyITcZFaPb4yjY7Xp10-Gs5nmJ22XEq-HiSeZsF90mDT1Q8WTgkz4W9nX2rc9KI_dSi/exec'
SITE_URL = (os.environ.get('SITE_URL') or 'https://sanberfc.github.io').rstrip('/')
BASE_PATH = re.sub(r'^https?://[^/]+', '', SITE_URL) + '/'   # "/sanbernardofutbol/" o "/" con dominio propio
CLUB = 'San Bernardo FC'

# ---------- textos ----------
TILDES = {'Martin': 'Martín', 'Nicolas': 'Nicolás', 'Sebastian': 'Sebastián', 'Vazquez': 'Vázquez',
          'Fernandez': 'Fernández', 'Julian': 'Julián', 'Ramirez': 'Ramírez', 'Benitez': 'Benítez',
          'Gonzalez': 'González', 'Diaz': 'Díaz', 'Joaquin': 'Joaquín', 'Matias': 'Matías', 'Ruben': 'Rubén',
          'Ivan': 'Iván', 'German': 'Germán', 'Hernan': 'Hernán', 'Agustin': 'Agustín', 'Andres': 'Andrés',
          'Tomas': 'Tomás', 'Lopez': 'López', 'Perez': 'Pérez', 'Rodriguez': 'Rodríguez', 'Martinez': 'Martínez',
          'Gomez': 'Gómez', 'Ramon': 'Ramón', 'Fabian': 'Fabián', 'Valentin': 'Valentín', 'Jose': 'José',
          'Ulises': 'Ulises', 'Alan': 'Alan', 'Ozuna': 'Ozuna', 'Rios': 'Ríos', 'Nuñez': 'Núñez'}
MAYUS = {'FC', 'CP', 'C.P.', 'LPK', 'CSKA', 'OVL', 'WI3', 'GF', 'SB', 'II', 'III', 'C', 'B', 'RAI', 'SADOP'}
CHICAS = {'de', 'del', 'y', 'la', 'el', 'los', 'las', 'con'}


def slug(s):
    """Igual que normJug_ de la web, con guiones: 'Rúa, Facundo' -> 'rua-facundo'."""
    s = unicodedata.normalize('NFD', str(s or ''))
    s = ''.join(c for c in s if not unicodedata.combining(c)).lower()
    return re.sub(r'[^a-z0-9]+', ' ', s).strip().replace(' ', '-')


def nombre_lindo(n):
    n = str(n).strip()
    if ',' in n:
        ap, no = [x.strip() for x in n.split(',', 1)]
        n = no + ' ' + ap
    return ' '.join(TILDES.get(w, w) for w in n.split())


def titulo(s):
    """'REAL SAN MARTÍN' -> 'Real San Martín', respetando siglas."""
    out = []
    for i, w in enumerate(str(s or '').split()):
        if w.upper() in MAYUS or re.search(r'[\d.+()]', w) and not w.isalpha():
            out.append(w.upper() if w.upper() in MAYUS else w)
        elif i > 0 and w.lower() in CHICAS:
            out.append(w.lower())
        else:
            out.append(w[:1].upper() + w[1:].lower())
    return ' '.join(out)


def fecha_linda(f):
    f = str(f or '').strip()
    m = re.match(r'^(\d{4})-(\d{2})-(\d{2})', f)
    if m:
        return '%d/%d/%s' % (int(m.group(3)), int(m.group(2)), m.group(1))
    m = re.match(r'^(\d{1,2})/(\d{1,2})/(\d{4})$', f)
    if m:
        return '%d/%d/%s' % (int(m.group(1)), int(m.group(2)), m.group(3))
    return ''


def num(x):
    try:
        return int(float(str(x).replace(',', '.')))
    except (TypeError, ValueError):
        return None


# ---------- imágenes (1200x630, lo que piden WhatsApp/Facebook) ----------
W, H = 1200, 630
NAVY, AZUL, ACENTO, GRIS = (13, 27, 42), (26, 58, 92), (232, 160, 32), (159, 176, 195)
F_BOLD = os.path.join(AQUI, 'fuentes', 'DejaVuSans-Bold.ttf')
F_REG = os.path.join(AQUI, 'fuentes', 'DejaVuSans.ttf')


def fuente(tam, bold=True):
    return ImageFont.truetype(F_BOLD if bold else F_REG, tam)


def fondo():
    im = Image.new('RGB', (W, H))
    d = ImageDraw.Draw(im)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(NAVY[i] * (1 - t) + AZUL[i] * t) for i in range(3)))
    d.rectangle([0, H - 14, W, H], fill=ACENTO)
    return im, d


def ajustar(d, texto, tam_max, ancho, bold=True, tam_min=28):
    tam = tam_max
    while tam > tam_min and d.textlength(texto, font=fuente(tam, bold)) > ancho:
        tam -= 2
    return fuente(tam, bold)


def escudo(d, cx, cy, r):
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=NAVY, outline=(255, 255, 255), width=max(3, r // 16))
    f = fuente(int(r * 0.78))
    d.text((cx, cy - r * 0.08), 'SB', font=f, fill=(255, 255, 255), anchor='mm')
    d.text((cx, cy + r * 0.55), '2007', font=fuente(max(12, int(r * 0.2))), fill=ACENTO, anchor='mm')


def pie(d, texto):
    d.text((60, H - 52), CLUB.upper(), font=fuente(26), fill=(255, 255, 255), anchor='ls')
    d.text((W - 60, H - 52), texto, font=fuente(26, False), fill=GRIS, anchor='rs')


def foto_redonda(url, lado):
    if not url:
        return None
    m = re.search(r'/d/([\w-]{20,})', url) or re.search(r'[?&]id=([\w-]{20,})', url)
    cands = ['https://lh3.googleusercontent.com/d/%s=w%d' % (m.group(1), lado * 2)] if m else []
    cands.append(url)
    for u in cands:
        try:
            req = urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'})
            data = urllib.request.urlopen(req, timeout=20).read()
            im = ImageOps.fit(Image.open(io.BytesIO(data)).convert('RGB'), (lado, lado))
            mask = Image.new('L', (lado, lado), 0)
            ImageDraw.Draw(mask).ellipse([0, 0, lado, lado], fill=255)
            im.putalpha(mask)
            return im
        except Exception:
            continue
    return None


def img_jugador(j, ruta):
    im, d = fondo()
    lado, cx, cy = 340, 250, 290
    ft = foto_redonda(j.get('foto'), lado)
    d.ellipse([cx - lado // 2 - 8, cy - lado // 2 - 8, cx + lado // 2 + 8, cy + lado // 2 + 8], fill=ACENTO)
    if ft:
        im.paste(ft, (cx - lado // 2, cy - lado // 2), ft)
    else:
        d.ellipse([cx - lado // 2, cy - lado // 2, cx + lado // 2, cy + lado // 2], fill=NAVY)
        ini = ''.join(w[0] for w in j['lindo'].split()[:2]).upper()
        d.text((cx, cy), ini, font=fuente(130), fill=(255, 255, 255), anchor='mm')
    x, ancho = 480, W - 480 - 60
    d.text((x, 150), 'FICHA DEL JUGADOR', font=fuente(28), fill=ACENTO, anchor='ls')
    partes = j['lindo'].split()
    l1, l2 = (' '.join(partes[:-1]), partes[-1]) if len(partes) > 1 else ('', partes[0])
    if l1:
        d.text((x, 225), l1, font=ajustar(d, l1, 58, ancho, False), fill=(255, 255, 255), anchor='ls')
    d.text((x, 315), l2.upper(), font=ajustar(d, l2.upper(), 84, ancho), fill=(255, 255, 255), anchor='ls')
    y = 400
    for txt in j['lineas']:
        d.text((x, y), txt, font=ajustar(d, txt, 40, ancho, False), fill=GRIS, anchor='ls')
        y += 56
    pie(d, 'Desde 2007')
    im.save(ruta, 'JPEG', quality=82, optimize=True)


def img_partido(p, ruta):
    im, d = fondo()
    escudo(d, 110, 105, 55)
    d.text((190, 95), p['torneo_l'].upper(), font=ajustar(d, p['torneo_l'].upper(), 34, W - 250), fill=ACENTO, anchor='ls')
    sub = ' · '.join(x for x in [p['ronda'], p['fecha_l']] if x)
    if sub:
        d.text((190, 140), sub, font=fuente(30, False), fill=GRIS, anchor='ls')
    gf, gc = p['gf'], p['gc']
    marc = '%s - %s' % (gf if gf is not None else '?', gc if gc is not None else '?')
    col = (255, 255, 255)
    if gf is not None and gc is not None:
        col = (86, 197, 150) if gf > gc else (239, 111, 108) if gf < gc else (230, 230, 230)
    d.text((W // 2, 330), marc, font=fuente(150), fill=col, anchor='mm')
    mitad = W // 2 - 60
    d.text((60, 470), 'SAN BERNARDO', font=ajustar(d, 'SAN BERNARDO', 46, mitad), fill=(255, 255, 255), anchor='ls')
    riv = p['rival_l'].upper()
    d.text((W - 60, 470), riv, font=ajustar(d, riv, 46, mitad), fill=(255, 255, 255), anchor='rs')
    if p.get('extra'):
        d.text((W // 2, 520), p['extra'], font=fuente(30, False), fill=GRIS, anchor='ms')
    pie(d, 'Ficha del partido')
    im.save(ruta, 'JPEG', quality=82, optimize=True)


def img_seccion(tit, sub, ruta, rotulo=''):
    im, d = fondo()
    escudo(d, W // 2, 175, 105)
    if rotulo:
        d.text((W // 2, 318), rotulo, font=fuente(30), fill=ACENTO, anchor='ms')
    d.text((W // 2, 395 if rotulo else 375), tit.upper(), font=ajustar(d, tit.upper(), 80, W - 120), fill=(255, 255, 255), anchor='ms')
    d.text((W // 2, 465 if rotulo else 450), sub, font=ajustar(d, sub, 36, W - 120, False), fill=GRIS, anchor='ms')
    pie(d, 'Desde 2007')
    im.save(ruta, 'JPEG', quality=82, optimize=True)


# ---------- páginas ----------
PLANTILLA = '''<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{tit}</title>
<meta name="description" content="{desc}">
<link rel="canonical" href="{url}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="{club}">
<meta property="og:locale" content="es_AR">
<meta property="og:url" content="{url}">
<meta property="og:title" content="{tit}">
<meta property="og:description" content="{desc}">
<meta property="og:image" content="{img}">
<meta property="og:image:secure_url" content="{img}">
<meta property="og:image:type" content="image/jpeg">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{tit}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{tit}">
<meta name="twitter:description" content="{desc}">
<meta name="twitter:image" content="{img}">
<meta name="theme-color" content="#0d1b2a">
<style>body{{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;background:#0d1b2a;color:#fff;font-family:-apple-system,Roboto,Arial,sans-serif;text-align:center;padding:24px}}a{{color:#e8a020;font-size:1.1rem}}</style>
</head>
<body>
<main><h1 style="font-size:1.3rem">{tit}</h1><p><a id="ir" href="{destino}">Abrir en la web de San Bernardo</a></p></main>
<script>location.replace({destino_js} + location.search.replace(/^\\?/, "&").replace(/^&$/, ""));</script>
</body>
</html>
'''


def pagina(carpeta, tit, desc, img_rel, destino):
    url = SITE_URL + '/' + carpeta + '/' if carpeta else SITE_URL + '/'
    os.makedirs(os.path.join(OUT, carpeta), exist_ok=True)
    e = lambda s: html.escape(s, quote=True)
    with open(os.path.join(OUT, carpeta, 'index.html'), 'w', encoding='utf-8') as fh:
        fh.write(PLANTILLA.format(tit=e(tit), desc=e(desc), url=e(url), club=e(CLUB),
                                  img=e(SITE_URL + '/' + img_rel), destino=e(destino),
                                  destino_js=json.dumps(destino)))


SECCIONES = [  # carpeta, destino en la web (?tab=...&sub=...), título, descripción, rótulo chico de la imagen
    ('inicio', 'tab=inicio', 'San Bernardo FC', 'Todos los partidos, goles y jugadores desde 2007.', ''),
    ('temporadas', 'tab=temporadas', 'Temporadas', 'Cada año de San Bernardo: torneos, resultados y estadísticas.', ''),
    ('jugadores', 'tab=jugadores', 'Jugadores', 'Todos los que jugaron en San Bernardo desde 2007, con su ficha.', ''),
    ('rankings', 'tab=rankings', 'Rankings', 'Goleadores, asistidores, presencias y más rankings históricos.', ''),
    ('rankings/partidos', 'tab=rankings&sub=partidos', 'Más partidos', 'Los que más partidos jugaron en San Bernardo.', 'RANKINGS'),
    ('rankings/goles', 'tab=rankings&sub=goles', 'Goleadores', 'Los máximos goleadores de la historia de San Bernardo.', 'RANKINGS'),
    ('rankings/asistencias', 'tab=rankings&sub=asistencias', 'Asistidores', 'Los que más goles dieron en San Bernardo.', 'RANKINGS'),
    ('rankings/figuras', 'tab=rankings&sub=figuras', 'Figuras', 'Los que más veces fueron figura del partido.', 'RANKINGS'),
    ('rankings/expulsiones', 'tab=rankings&sub=expulsiones', 'Expulsiones', 'Los que más rojas vieron en San Bernardo.', 'RANKINGS'),
    ('rankings/penales', 'tab=rankings&sub=penales', 'Goles de penal', 'Los que más goles de penal hicieron en San Bernardo.', 'RANKINGS'),
    ('rankings/tiros-libres', 'tab=rankings&sub=tiros-libres', 'Goles de tiro libre', 'Los que más goles de tiro libre hicieron en San Bernardo.', 'RANKINGS'),
    ('rankings/goleador-del-anio', 'tab=rankings&sub=goleador-del-anio', 'Goleador del año', 'Quién fue el máximo goleador de San Bernardo cada año, y cuántas veces lo fue cada uno.', 'RANKINGS'),
    ('rankings/arqueros', 'tab=rankings&sub=arqueros', 'Arqueros', 'Los arqueros de San Bernardo: partidos, goles recibidos y vallas invictas.', 'RANKINGS'),
    ('arqueros', 'tab=rankings&sub=arqueros', 'Arqueros', 'Los arqueros de San Bernardo: partidos, goles recibidos y vallas invictas.', 'RANKINGS'),
    ('partidos', 'tab=partidos', 'Partidos', 'Todos los partidos de San Bernardo desde 2007.', ''),
    ('fotos', 'tab=fotos', 'Fotos', 'Los álbumes de fotos de San Bernardo, partido por partido.', ''),
    ('tecnicos', 'tab=tecnicos', 'Técnicos', 'Los técnicos de San Bernardo y sus campañas.', ''),
    ('tecnicos/linea-de-tiempo', 'tab=tecnicos&sub=linea-de-tiempo', 'Línea de tiempo', 'Quién dirigió a San Bernardo en cada campaña.', 'TÉCNICOS'),
    ('palmares', 'tab=palmares', 'Palmarés', 'Títulos y campañas de San Bernardo.', ''),
    ('arbol', 'tab=arbol', 'Árbol genealógico', 'Quién trajo a quién en la historia de San Bernardo.', ''),
    ('arbol/camadas', 'tab=arbol&sub=camadas', 'Camadas por año', 'Los que llegaron a San Bernardo cada año.', 'ÁRBOL GENEALÓGICO'),
    ('cronicas', 'tab=cronicas', 'Crónicas', 'Las crónicas de los partidos de San Bernardo.', ''),
    ('cronicas/por-partido', 'tab=cronicas&sub=por-partido', 'Por partido', 'Las crónicas de San Bernardo ordenadas partido por partido.', 'CRÓNICAS'),
    ('camisetas', 'tab=camisetas', 'Camisetas', 'Quién se lleva las camisetas a lavar después de cada partido.', ''),
]


def cargar(argv):
    if len(argv) > 1:
        with open(argv[1], encoding='utf-8') as fh:
            return json.load(fh)
    req = urllib.request.Request(WEB_URL + '?api=links', headers={'User-Agent': 'Mozilla/5.0'})
    return json.loads(urllib.request.urlopen(req, timeout=120).read().decode('utf-8'))


def main(argv):
    datos = cargar(argv)
    if not datos.get('ok'):
        sys.exit('La web devolvió un error: %s' % datos.get('error'))
    shutil.rmtree(OUT, ignore_errors=True)
    os.makedirs(os.path.join(OUT, 'img'))
    shutil.copy(os.path.join(RAIZ, 'index.html'), os.path.join(OUT, 'index.html'))
    puente = BASE_PATH  # la página puente abre la web y resuelve el navegador de Instagram

    # Portada del sitio: imagen general (la usa también el index.html puente)
    img_seccion(CLUB, 'Todos los partidos, goles y jugadores desde 2007', os.path.join(OUT, 'img', 'sb.jpg'))

    for carpeta, destino, tit, desc, rotulo in SECCIONES:
        nom = carpeta.replace('/', '-')
        img_seccion(tit, desc, os.path.join(OUT, 'img', 's-%s.jpg' % nom), rotulo)
        t = tit if tit == CLUB else '%s · %s' % (tit if not rotulo else rotulo.capitalize() + ': ' + tit, CLUB)
        pagina(carpeta, t, desc, 'img/s-%s.jpg' % nom, puente + '?' + destino)

    # Una página por temporada: /temporadas/2025/ (los filtros extra, como ?t=clausura, viajan en el link)
    años = sorted({num(p.get('anio')) for p in datos.get('partidos', []) if num(p.get('anio'))})
    for a in años:
        img_seccion('Temporada %d' % a, 'Torneos, resultados y estadísticas del año', os.path.join(OUT, 'img', 's-temporada-%d.jpg' % a), 'TEMPORADAS')
        pagina('temporadas/%d' % a, 'Temporada %d · %s' % (a, CLUB), 'La temporada %d de San Bernardo: torneos, resultados, goleadores y estadísticas.' % a,
               'img/s-temporada-%d.jpg' % a, puente + '?tab=temporadas&anio=%d' % a)

    vistos, n_j = {}, 0
    os.makedirs(os.path.join(OUT, 'img', 'j'))
    for j in datos.get('jugadores', []):
        s = slug(j['nombre'])
        if not s or s in vistos:
            if s:
                print('Aviso: %s y %s dan el mismo link (%s); queda el primero' % (vistos[s], j['nombre'], s))
            continue
        vistos[s] = j['nombre']
        j['lindo'] = nombre_lindo(j['nombre'])
        pj, gol = num(j.get('pj')) or 0, num(j.get('goles')) or 0
        lineas = []
        if pj:
            lineas.append('%d partido%s · %d gol%s' % (pj, '' if pj == 1 else 's', gol, '' if gol == 1 else 'es'))
        if j.get('desde'):
            lineas.append('En SB desde %s' % j['desde'] if j.get('hasta') in (None, j['desde']) or not j.get('hasta')
                          else 'En SB de %s a %s' % (j['desde'], j['hasta']))
        j['lineas'] = lineas
        img_jugador(j, os.path.join(OUT, 'img', 'j', s + '.jpg'))
        desc = 'Ficha del jugador en la web de San Bernardo' + (': ' + ', '.join(lineas).replace(' · ', ', ').replace('En SB', 'en SB') + '.' if lineas else '.')
        pagina('j/' + s, '%s · %s' % (j['lindo'], CLUB), desc, 'img/j/%s.jpg' % s,
               puente + '?jugador=' + urllib.request.quote(j['nombre']))
        n_j += 1

    n_p = 0
    os.makedirs(os.path.join(OUT, 'img', 'p'))
    for p in datos.get('partidos', []):
        pid = str(p.get('id') or '').strip()
        if not re.match(r'^[\w-]+$', pid):
            continue
        p['gf'], p['gc'] = num(p.get('gf')), num(p.get('gc'))
        p['rival_l'] = titulo(p.get('rival')) or 'Rival'
        p['torneo_l'] = titulo(p.get('torneo'))
        p['fecha_l'] = fecha_linda(p.get('fecha'))
        p['ronda'] = str(p.get('ronda') or '').strip()
        pen = ''
        dfn = str(p.get('definicion') or '').upper()
        if 'PENALES' in dfn:
            pen = 'Ganó por penales' if 'GANADO' in dfn else 'Perdió por penales'
        p['extra'] = pen
        marc = '%s-%s' % (p['gf'], p['gc']) if p['gf'] is not None and p['gc'] is not None else 'vs'
        tit = 'San Bernardo %s %s' % (marc, p['rival_l'])
        desc = ' · '.join(x for x in [p['torneo_l'], p['ronda'], p['fecha_l'], pen] if x)
        desc = (desc + '. ' if desc else '') + 'Ficha del partido: goles, figura, fotos y más.'
        img_partido(p, os.path.join(OUT, 'img', 'p', pid + '.jpg'))
        pagina('p/' + pid, tit, desc, 'img/p/%s.jpg' % pid, puente + '?partido=' + pid)
        n_p += 1

    # 404: links nuevos que todavía no tienen página (se arman en la próxima corrida) igual abren la web
    with open(os.path.join(AQUI, '404.html'), encoding='utf-8') as fh:
        t = fh.read().replace('__BASE__', BASE_PATH)
    with open(os.path.join(OUT, '404.html'), 'w', encoding='utf-8') as fh:
        fh.write(t)
    with open(os.path.join(OUT, '.nojekyll'), 'w') as fh:
        fh.write('')
    print('Listo: %d jugadores, %d partidos, %d secciones, %d temporadas (datos del %s)' % (n_j, n_p, len(SECCIONES), len(años), datos.get('generado')))


if __name__ == '__main__':
    main(sys.argv)
