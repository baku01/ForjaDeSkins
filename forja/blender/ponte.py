"""Roda DENTRO do Blender. Substitui o Blender MCP: executa código, descreve a cena e tira fotos.

argumentos após `--`: arquivo JSON {codigo, salvar, foto, vista, px, saida}
"""
import contextlib
import io
import json
import sys
import traceback
from pathlib import Path
import bpy
from mathutils import Vector

J = json.loads(Path(sys.argv[sys.argv.index('--') + 1]).read_text())
r = dict(ok=True)
buf = io.StringIO()
if J.get('codigo'):
    try:
        with contextlib.redirect_stdout(buf):
            exec(compile(J['codigo'], J.get('nome', '<codigo>'), 'exec'), {'__name__': '__main__', 'bpy': bpy, 'args': J.get('args', [])})
    except Exception:
        r.update(ok=False, erro=traceback.format_exc())
r['saida'] = buf.getvalue()


def caixa(obs):
    q = [o.matrix_world @ Vector(c) for o in obs for c in o.bound_box]
    return (Vector(map(min, zip(*q))), Vector(map(max, zip(*q)))) if q else (Vector((-1,) * 3), Vector((1,) * 3))


s = bpy.context.scene
r['cena'] = dict(blender=bpy.app.version_string, arquivo=bpy.data.filepath, quadros=[s.frame_start, s.frame_end], objetos=[
    dict(nome=o.name, tipo=o.type, local=[round(x, 3) for x in o.location], tamanho=[round(x, 3) for x in o.dimensions],
         visivel=not o.hide_render, **(dict(vertices=len(o.data.vertices), faces=len(o.data.polygons),
         materiais=[m.name for m in o.data.materials if m]) if o.type == 'MESH' else
         dict(ossos=len(o.data.bones)) if o.type == 'ARMATURE' else {})) for o in s.objects])
if J.get('foto') and r['ok']:
    obs = [o for o in s.objects if o.type == 'MESH' and not o.hide_render]
    lo, hi = caixa(obs)
    c, tam = (lo + hi) / 2, max((hi - lo).length, .01)
    v = Vector(dict(frente=(0, -1, .1), costas=(0, 1, .1), lado=(1, 0, .1), cima=(0, -.01, 1),
                    jogo=(-.25, -1, 1.05)).get(J.get('vista'), (.8, -1, .5))).normalized()
    cam = bpy.data.objects.new('_foto', bpy.data.cameras.new('_foto'))
    s.collection.objects.link(cam)
    cam.location, cam.rotation_euler = c + v * tam * 3, (-v).to_track_quat('-Z', 'Y').to_euler()
    cam.data.type, cam.data.ortho_scale, cam.data.clip_end = 'ORTHO', tam * .85, tam * 10
    antes = s.camera, s.render.engine
    s.camera, s.render.engine = cam, 'BLENDER_WORKBENCH'
    s.display.shading.color_type = 'TEXTURE'
    s.render.resolution_x = s.render.resolution_y = J.get('px', 900)
    s.render.image_settings.file_format = 'PNG'
    s.render.filepath = J['foto']
    bpy.ops.render.render(write_still=True)
    s.camera, s.render.engine = antes
    bpy.data.objects.remove(cam)
if J.get('salvar') and r['ok']:
    bpy.ops.wm.save_as_mainfile(filepath=J['salvar'])
Path(J['saida']).write_text(json.dumps(r, ensure_ascii=False, indent=1))
