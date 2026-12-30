"""Roda DENTRO do Blender (sem pyritofile). Lê um trabalho JSON e grava imagens.

{objetos:[{npz, texturas:[png|null], desloca:[x,y,z]}], vistas:{nome:[x,y,z]}, px:[w,h], escala, saida,
 formato:'PNG'|'JPEG', seguir:bool, fundo:[r,g,b], rotulos:[...]}  npz: P(F,N,3) tris uv mat
"""
import json
import sys
from pathlib import Path
import bpy
import numpy as np
from mathutils import Vector

J = json.loads(Path(sys.argv[sys.argv.index('--') + 1]).read_text())
bpy.ops.wm.read_factory_settings(use_empty=True)
s = bpy.context.scene
s.render.engine = 'BLENDER_WORKBENCH'
sh = s.display.shading
sh.light, sh.color_type = J.get('luz', 'FLAT'), 'TEXTURE'
sh.show_cavity, sh.cavity_type = True, 'WORLD'
sh.background_type, sh.background_color = 'VIEWPORT', J.get('fundo', [.12, .15, .13])
sh.show_backface_culling = J.get('uma_face', False)
s.display.render_aa = J.get('aa', '8')
s.view_settings.view_transform = 'Standard'
r = s.render
r.film_transparent = bool(J.get('transparente'))
r.resolution_x, r.resolution_y = J['px']
r.resolution_percentage = 100
r.image_settings.file_format = J.get('formato', 'PNG')
r.image_settings.color_mode = 'RGBA' if J.get('transparente') else 'RGB'
cam = bpy.data.objects.new('camera', bpy.data.cameras.new('camera'))
s.collection.objects.link(cam)
s.camera = cam
cam.data.type = 'ORTHO'
cam.data.clip_end = 100
imgs, objs = {}, []
for o in J['objetos']:
    d = np.load(o['npz'])
    P, T = d['P'], d['tris']
    me = bpy.data.meshes.new('m')
    me.from_pydata(P[0].tolist(), [], T.tolist())
    ob = bpy.data.objects.new('m', me)
    ob.location = o.get('desloca', (0, 0, 0))
    s.collection.objects.link(ob)
    me.uv_layers.new().data.foreach_set('uv', (d['uv'][T.ravel()] * [1, -1] + [0, 1]).astype(np.float32).ravel())
    for t in o['texturas']:
        m = bpy.data.materials.new('mat')
        m.use_nodes = True
        n = m.node_tree.nodes.new('ShaderNodeTexImage')
        n.image = imgs.setdefault(t, bpy.data.images.load(t))
        m.node_tree.nodes.active = n
        me.materials.append(m)
    me.polygons.foreach_set('material_index', d['mat'].astype(np.int32))
    me.polygons.foreach_set('use_smooth', np.ones(len(T), bool))
    me.update()
    objs.append((me, P))
saida = Path(J['saida'])
saida.mkdir(parents=True, exist_ok=True)
F = max(len(P) for _, P in objs)
for f in range(F):
    for me, P in objs:
        me.vertices.foreach_set('co', P[min(f, len(P) - 1)].astype(np.float32).ravel())
        me.update()
    alvo = Vector(J.get('alvo', [0, 0, 1.05]))
    if J.get('seguir'):
        m = np.median(objs[-1][1][min(f, len(objs[-1][1]) - 1)], 0)
        alvo = Vector((float(m[0]) if len(objs) == 1 else 0, float(m[1]), .45 * alvo[2] + .55 * float(m[2])))
    if J.get('alvos'):
        alvo = Vector(J['alvos'][f])
    for nome, v in J['vistas'].items():
        v = Vector(v).normalized() * 20
        cam.location = alvo + v
        cam.rotation_euler = (-v).to_track_quat('-Z', 'Y').to_euler()
        cam.data.ortho_scale = J['escala']
        r.filepath = str(saida / (f'{f:04d}_{nome}' if len(J['vistas']) > 1 else f'{f:04d}'))
        bpy.ops.render.render(write_still=True)
