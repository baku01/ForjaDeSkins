"""Roda DENTRO do Blender: reduz a malha esculpida e abre a UV em ilhas. {entrada, saida, triangulos}"""
import json
import sys
from pathlib import Path
import bmesh
import bpy
import numpy as np

J = json.loads(Path(sys.argv[sys.argv.index('--') + 1]).read_text())
d = np.load(J['entrada'])
bpy.ops.wm.read_factory_settings(use_empty=True)
me = bpy.data.meshes.new('e')
me.from_pydata(d['p'].tolist(), [], d['f'].tolist())
ob = bpy.data.objects.new('e', me)
bpy.context.scene.collection.objects.link(ob)
bpy.context.view_layer.objects.active = ob
ob.select_set(True)
bm = bmesh.new()
bm.from_mesh(me)
bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
bm.to_mesh(me)
bm.free()
m = ob.modifiers.new('r', 'DECIMATE')
m.ratio = min(1., J['triangulos'] / len(me.polygons))
bpy.ops.object.modifier_apply(modifier='r')
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.mesh.quads_convert_to_tris()
bpy.ops.uv.smart_project(angle_limit=np.radians(72), island_margin=.004, area_weight=.3, scale_to_bounds=False)
bpy.ops.uv.average_islands_scale()
bpy.ops.object.mode_set(mode='OBJECT')
n = len(me.polygons)
L = np.zeros(n * 3, int)
me.loops.foreach_get('vertex_index', L)
U = np.zeros(n * 6)
me.uv_layers.active.data.foreach_get('uv', U)
P = np.zeros(len(me.vertices) * 3)
me.vertices.foreach_get('co', P)
P, U = P.reshape(-1, 3), U.reshape(-1, 2)
# um vértice por (posição, uv)
ch, prim, inv = np.unique(np.c_[L, np.round(U, 6)], axis=0, return_index=True, return_inverse=True)
F = inv.reshape(-1, 3)
par = np.arange(len(ch))


def r(x):
    while par[x] != x:
        par[x] = par[par[x]]
        x = par[x]
    return x


for a, b, c in F.tolist():
    par[r(a)] = r(b)
    par[r(b)] = r(c)
ilha = np.unique([r(i) for i in range(len(ch))], return_inverse=True)[1]
np.savez(J['saida'], p=P[L[prim]], f=F, uv=U[prim], ilha=ilha)
print('reduzida', n, 'triângulos,', len(ch), 'vértices,', ilha.max() + 1, 'ilhas')
